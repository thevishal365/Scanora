import asyncio
import time
from dataclasses import replace
from threading import Event
from types import SimpleNamespace

from fastapi.testclient import TestClient

import main
from main import app
from services import gemini_service
from tests.helpers import FakeGeminiClient, PNG_BYTES


def new_session(client):
    response = client.post("/api/session")
    assert response.status_code == 201
    assert response.headers["cache-control"] == "no-store"
    return {"Authorization": f"Bearer {response.json()['session_token']}"}


def fixture_analysis(source_id="source-1"):
    return {"overall_summary": "Synthetic results", "reports": [{
        "source_id": source_id, "report_name": "Fixture report", "summary": "Summary",
        "key_findings": [], "important_values": [], "simple_explanation": "Synthetic",
    }]}


def upload(client, headers=None, count=1):
    files = [("files", (f"synthetic-{index}.png", PNG_BYTES, "image/png")) for index in range(count)]
    return client.post("/api/analyze", headers=headers, files=files)


def test_reserved_task_requires_its_owner_and_cancels_idempotently():
    with TestClient(app) as client:
        owner = new_session(client)
        other = new_session(client)
        reservation = client.post("/api/analyze/reserve", headers=owner)
        assert reservation.status_code == 201
        body = {"task_id": reservation.json()["task_id"]}
        for action in ("status", "cancel", "delete"):
            path = f"/api/analyze/{action}"
            assert client.post(path, json=body).status_code == 401
            assert client.post(path, headers=other, json=body).status_code == 404
        for _ in range(2):
            assert client.post("/api/analyze/cancel", headers=owner, json=body).json()["status"] == "cancelled"
        assert upload(client, {**owner, "X-Scanora-Task": body["task_id"]}).status_code == 409
        assert upload(client, {**other, "X-Scanora-Task": body["task_id"]}).status_code == 404
        assert client.delete("/api/session", headers=owner).status_code == 204
        assert client.post("/api/analyze/status", headers=owner, json=body).status_code == 401


def test_session_expiry_revokes_credential_and_removes_owned_state(client, monkeypatch, poll_analysis):
    async def analyze(_files, _ids):
        return fixture_analysis()

    monkeypatch.setattr(main, "analyze_report_files", analyze)
    submission = upload(client)
    task_id = submission.json()["task_id"]
    result = poll_analysis(client, submission).json()
    analysis_id = result["analysis_id"]
    token = client.headers["Authorization"].split()[1]
    client.portal.call(lambda: setattr(main.state.sessions[token], "deadline", time.monotonic()))
    assert client.post("/api/analyze/status", json={"task_id": task_id}).status_code == 401
    assert task_id not in main.state.tasks
    assert analysis_id not in main.state.contexts


def test_idle_cleanup_releases_report_without_another_request(client, monkeypatch, poll_analysis):
    async def analyze(_files, _ids):
        return fixture_analysis()

    monkeypatch.setattr(main, "analyze_report_files", analyze)
    monkeypatch.setattr(main, "settings", replace(main.settings, cleanup_seconds=0.02))
    submission = upload(client)
    task_id = submission.json()["task_id"]
    analysis_id = poll_analysis(client, submission).json()["analysis_id"]

    async def expire_and_wait():
        # Run the production sweeper with a short interval without making an API call.
        sweeper = asyncio.create_task(main.sweep())
        try:
            main.state.tasks[task_id].deadline = time.monotonic()
            async with asyncio.timeout(1):
                while task_id in main.state.tasks:
                    await asyncio.sleep(0.01)
            assert analysis_id not in main.state.contexts
        finally:
            sweeper.cancel()
            await asyncio.gather(sweeper, return_exceptions=True)

    client.portal.call(expire_and_wait)


def test_delete_task_revokes_its_context_and_preserves_other_session(client, monkeypatch, poll_analysis):
    async def analyze(_files, _ids):
        return fixture_analysis()

    monkeypatch.setattr(main, "analyze_report_files", analyze)
    submission = upload(client)
    result = poll_analysis(client, submission).json()
    task_body = {"task_id": submission.json()["task_id"]}
    other = new_session(client)
    assert client.post("/api/analyze/delete", headers=other, json=task_body).status_code == 404
    assert client.post("/api/analyze/delete", json=task_body).status_code == 204
    assert client.post("/api/analyze/status", json=task_body).status_code == 404
    assert client.post("/api/chat", json={"analysis_id": result["analysis_id"], "message": "Explain"}).status_code == 404
    assert client.post("/api/analyze/reserve", headers=other).status_code == 201


def test_cancel_during_provider_response_cannot_publish_or_start_another_file(client, monkeypatch):
    monkeypatch.setenv("SCANORA_REPORT_CONCURRENCY", "1")
    started = Event()
    closed = Event()
    calls = []

    class Provider:
        async def generate_content(self, **kwargs):
            calls.append(kwargs)
            started.set()
            try:
                await asyncio.Future()
            except asyncio.CancelledError:
                return SimpleNamespace(parsed=fixture_analysis())

    class Client(FakeGeminiClient):
        async def __aexit__(self, *_exc):
            closed.set()

    monkeypatch.setattr(gemini_service, "_settings", lambda: ("fixture-key", "fixture-model"))
    monkeypatch.setattr(gemini_service.genai, "Client", lambda **_kwargs: Client(Provider()))
    submission = upload(client, count=2)
    assert submission.status_code == 202
    assert started.wait(2)
    body = {"task_id": submission.json()["task_id"]}
    assert client.post("/api/analyze/cancel", json=body).json()["status"] == "cancelled"
    assert closed.wait(2)
    assert client.post("/api/analyze/status", json=body).json() == {**body, "status": "cancelled"}
    assert len(calls) == 1
    assert not main.state.contexts


def test_cancel_interrupts_retry_delay_and_redacts_provider_message(client, monkeypatch, caplog):
    started = Event()
    closed = Event()
    calls = []
    private_data = "synthetic-patient-credential"

    class Provider:
        async def generate_content(self, **kwargs):
            calls.append(kwargs)
            started.set()
            raise RuntimeError(f"temporarily overloaded {private_data}")

    class Client(FakeGeminiClient):
        async def __aexit__(self, *_exc):
            closed.set()

    monkeypatch.setattr(gemini_service, "_settings", lambda: ("fixture-key", "fixture-model"))
    monkeypatch.setattr(gemini_service.genai, "Client", lambda **_kwargs: Client(Provider()))
    submission = upload(client)
    assert submission.status_code == 202
    assert started.wait(2)
    body = {"task_id": submission.json()["task_id"]}
    assert client.post("/api/analyze/cancel", json=body).json()["status"] == "cancelled"
    assert closed.wait(2)
    assert len(calls) == 1
    assert "Gemini retry category=transient" in caplog.text
    assert private_data not in caplog.text


def test_completed_task_wins_when_cancellation_arrives_after_publication(client, monkeypatch, poll_analysis):
    async def analyze(_files, _ids):
        return fixture_analysis()

    monkeypatch.setattr(main, "analyze_report_files", analyze)
    submission = upload(client)
    result = poll_analysis(client, submission).json()
    body = {"task_id": result["task_id"]}
    for _ in range(2):
        assert client.post("/api/analyze/cancel", json=body).json()["status"] == "completed"
    assert client.post("/api/analyze/status", json=body).json()["analysis_id"] == result["analysis_id"]


def test_unused_sessions_clear_at_capacity_without_evicting_a_live_result(monkeypatch):
    from config import Settings
    from session_state import SessionState

    clock = [1000.0]
    monkeypatch.setattr("session_state.time.monotonic", lambda: clock[0])
    monkeypatch.setattr("session_state.MAX_SESSIONS", 2)
    state = SessionState(Settings())
    used = state.create_session()
    owner = state.session(used)
    task = state.tasks[state.reserve(owner)]
    owner.unused_deadline = None  # Actual upload admission activates the session.
    state.finish(task, "completed", analysis=fixture_analysis())
    unused = state.create_session()
    clock[0] += 60
    fresh = state.create_session()
    assert unused not in state.sessions
    assert fresh in state.sessions
    assert state.context(task.analysis_id, owner).status == "completed"
