import asyncio
import json
from dataclasses import replace
from types import SimpleNamespace

import pytest
import httpx
from fastapi.testclient import TestClient
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse

import main
import serve_production
from config import Settings, load_settings
from evaluation.live_chat import authorized_chat_workload, evaluate
from security_headers import CSP, SecurityHeaders
from services.analysis_schema import GeminiServiceError
from services.provider_limits import ProviderLimits
from session_state import SessionState


def test_production_topology_and_proxy_validation(monkeypatch):
    monkeypatch.setenv("SCANORA_ENV", "production")
    monkeypatch.setenv("SCANORA_ALLOWED_ORIGINS", "https://scanora.example")
    monkeypatch.setenv("SCANORA_PROVIDER_ENABLED", "0")
    monkeypatch.setenv("WEB_CONCURRENCY", "2")
    with pytest.raises(RuntimeError, match="one worker"):
        load_settings()
    monkeypatch.setenv("WEB_CONCURRENCY", "1")
    monkeypatch.setenv("SCANORA_TRUSTED_PROXIES", "*")
    with pytest.raises(RuntimeError, match="exact IP"):
        load_settings()
    monkeypatch.setenv("SCANORA_TRUSTED_PROXIES", "127.0.0.1")
    assert load_settings().trusted_proxies == ("127.0.0.1",)


def test_readiness_is_local_and_discloses_no_configuration(client, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/ready").json() == {"status": "unavailable"}
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-credential")
    monkeypatch.setenv("GEMINI_MODEL", "synthetic-model")
    response = client.get("/api/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_headers_cover_frontend_api_and_preflight(client):
    app = Starlette()
    app.add_route("/", lambda request: PlainTextResponse("synthetic"))
    response = TestClient(SecurityHeaders(app, enforce_csp=True)).get("/")
    assert response.headers["Content-Security-Policy"] == CSP
    assert response.headers["X-Frame-Options"] == "DENY"
    preflight = client.options("/api/chat", headers={
        "Origin": main.settings.origins[0], "Access-Control-Request-Method": "POST",
    })
    assert preflight.headers["Cache-Control"] == "no-store"
    assert preflight.headers["Referrer-Policy"] == "no-referrer"


def test_provider_limits_count_attempts_across_sessions_and_expire_window(monkeypatch):
    now = [0]
    monkeypatch.setattr("services.provider_limits.time.monotonic", lambda: now[0])
    limits = ProviderLimits(replace(Settings(), provider_attempts_per_minute=2, provider_attempts_per_session=1))
    first = SimpleNamespace(provider_attempts=0)
    second = SimpleNamespace(provider_attempts=0)
    third = SimpleNamespace(provider_attempts=0)
    limits.admit(first)
    with pytest.raises(GeminiServiceError, match="provider_budget"):
        limits.admit(first)
    limits.admit(second)
    with pytest.raises(GeminiServiceError, match="provider_budget"):
        limits.admit(third)
    now[0] = 60
    limits.admit(third)
    limits.record("quota")
    with pytest.raises(GeminiServiceError, match="provider_paused"):
        limits.admit(SimpleNamespace(provider_attempts=0))


def test_provider_disablement_stops_dispatch():
    limits = ProviderLimits(replace(Settings(), provider_enabled=False))
    with pytest.raises(GeminiServiceError, match="provider_paused"):
        limits.admit(SimpleNamespace(provider_attempts=0))


def test_render_launcher_uses_platform_port_without_frontend(monkeypatch, tmp_path):
    monkeypatch.setenv("SCANORA_ENV", "production")
    monkeypatch.setenv("SCANORA_ALLOWED_ORIGINS", "https://scanora.example")
    monkeypatch.setenv("SCANORA_PROVIDER_ENABLED", "0")
    monkeypatch.setenv("SCANORA_STATIC_DIR", str(tmp_path / "missing"))
    monkeypatch.setenv("PORT", "18217")
    monkeypatch.setattr("sys.argv", ["serve_production", "--render"])
    calls = []
    monkeypatch.setattr(serve_production.uvicorn, "run", lambda app, **options: calls.append((app, options)))
    serve_production.main()
    assert calls[0][0] is main.app
    assert calls[0][1]["port"] == 18217
    assert calls[0][1]["host"] == "0.0.0.0"
    assert calls[0][1]["workers"] == 1
    assert not calls[0][1]["proxy_headers"]


def test_disabled_provider_rejects_authorized_requests_before_reading_bodies(monkeypatch):
    monkeypatch.setattr(main, "settings", replace(main.settings, provider_enabled=False))

    async def exercise():
        async with main.app.router.lifespan_context(main.app), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=main.app), base_url="http://local.invalid"
        ) as client:
            session = await client.post("/api/session")
            auth = {"Authorization": "Bearer " + session.json()["session_token"]}

            async def unread_body():
                pytest.fail("Provider-disabled requests must not read submitted report or chat content.")
                yield b""

            for path in ("/api/analyze/reserve", "/api/analyze", "/api/chat"):
                response = await client.post(path, headers=auth, content=unread_body())
                assert response.status_code == 503
                assert response.headers["Cache-Control"] == "no-store"
            assert (await client.get("/api/health")).status_code == 200
            assert (await client.delete("/api/session", headers=auth)).status_code == 204

    asyncio.run(exercise())


def test_result_capacity_is_released_after_deletion(monkeypatch):
    monkeypatch.setattr("session_state.MAX_RETAINED_RESULT_BYTES", 2)
    state = SessionState(Settings())
    token = state.create_session()
    owner = state.session(token)
    first, second = state.reserve(owner), state.reserve(owner)
    state.finish(state.tasks[first], "completed", analysis={})
    state.finish(state.tasks[second], "completed", analysis={})
    assert state.retained_result_bytes == 2
    assert state.tasks[second].error_status == 503
    assert state.tasks[second].analysis is None
    state.delete_task(first, state.tasks[first])
    third = state.reserve(owner)
    state.finish(state.tasks[third], "completed", analysis={})
    assert state.tasks[third].status == "completed"
    state.delete_session(token)
    assert state.retained_result_bytes == 0


def test_live_chat_requires_explicit_opt_in_and_bounded_synthetic_cases():
    args = SimpleNamespace(authorized=True, max_cases=2, max_requests=2, max_bytes=10_000)
    credentials = {"SCANORA_EVAL_GEMINI_API_KEY": "test-key", "SCANORA_EVAL_GEMINI_MODEL": "test-model"}
    with pytest.raises(ValueError, match="explicit authorization"):
        authorized_chat_workload(args, credentials)
    environment = {**credentials, "SCANORA_ENABLE_LIVE_EVALUATION": "1"}
    assert len(authorized_chat_workload(args, environment)[-1]) == 2
    args.max_bytes = 1
    with pytest.raises(ValueError, match="byte cap"):
        authorized_chat_workload(args, environment)


def test_live_chat_review_saves_mock_reply_only_to_requested_file(monkeypatch, tmp_path):
    review = tmp_path / "review.jsonl"
    args = SimpleNamespace(authorized=True, max_cases=1, max_requests=1, max_bytes=10_000, review_output=review)
    environment = {"SCANORA_ENABLE_LIVE_EVALUATION": "1", "SCANORA_EVAL_GEMINI_API_KEY": "test-key",
                   "SCANORA_EVAL_GEMINI_MODEL": "test-model"}
    raw_reply = {"answer": "Synthetic reply for human review.", "kind": "education",
                 "language": "en", "citations": []}

    async def fake_reply(*args, **kwargs):
        assert kwargs["retries"] == 0
        return raw_reply

    monkeypatch.setattr("services.gemini_service.generate_grounded_reply", fake_reply)
    summary = asyncio.run(evaluate(args, environment))
    entry = json.loads(review.read_text(encoding="utf-8"))
    assert entry["reply"] == raw_reply
    assert raw_reply["answer"] not in json.dumps(summary)
    with pytest.raises(FileExistsError):
        asyncio.run(evaluate(args, environment))


def test_live_chat_can_prepare_a_named_definition_without_provider_dispatch():
    args = SimpleNamespace(authorized=True, max_cases=1, max_requests=1, max_bytes=8192,
                           case_id=["pcv-definition"])
    environment = {"SCANORA_ENABLE_LIVE_EVALUATION": "1", "SCANORA_EVAL_GEMINI_API_KEY": "test-key",
                   "SCANORA_EVAL_GEMINI_MODEL": "test-model"}
    _, _, _, [(case, selection, history)] = authorized_chat_workload(args, environment)
    assert case["id"] == "pcv-definition"
    assert selection.payload["measurements"] == history == []
    args.case_id = ["generic-definition-fallback"]
    with pytest.raises(ValueError, match="built-in review scenario set"):
        authorized_chat_workload(args, environment)


def test_shutdown_revokes_sessions_and_waits_for_upload_cleanup():
    async def run():
        state = SessionState(Settings())
        owner = state.session(state.create_session())
        stopped = asyncio.Event()

        async def upload():
            try:
                await asyncio.Future()
            finally:
                stopped.set()

        owner.uploads.add(asyncio.create_task(upload()))
        await asyncio.sleep(0)
        await state.close()
        assert stopped.is_set()
        assert not state.sessions

    asyncio.run(run())
