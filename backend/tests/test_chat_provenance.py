import asyncio
import base64
import re
import time

import pytest

import main as main_module
from report_upload import HUMAN_ERRORS
from tests.helpers import PNG_BYTES, issue_context, session_headers


def _analysis():
    return {
        "overall_summary": "Fixture summary",
        "reports": [
            {
                "source_id": "source-1",
                "report_name": "Test Report",
                "summary": "Fixture summary",
                "key_findings": ["Fixture finding"],
                "important_values": [
                    {
                        "name": "Hemoglobin",
                        "value": "13.2",
                        "unit": "g/dL",
                        "reference_range": "12.0 - 16.0",
                        "page": 1,
                        "extraction_status": "clear",
                        "printed_flag": None,
                        "evidence_text": "Hemoglobin 13.2 g/dL 12.0 - 16.0",
                        "evaluation_status": "within_range",
                    }
                ],
                "simple_explanation": "Fixture explanation",
            }
        ],
        "warnings": [],
    }


@pytest.fixture()
def patched_chat(monkeypatch):
    calls = []

    async def fake_answer(report_context, history, user_message):
        calls.append(
            {
                "report_context": report_context,
                "history": history,
                "user_message": user_message,
            }
        )
        return "Fixture answer"

    monkeypatch.setattr(main_module, "answer_report_question", fake_answer)
    return calls


@pytest.fixture
def context_id(client, monkeypatch, poll_analysis):
    return issue_context(client, monkeypatch, poll_analysis, _analysis())


def test_context_credential_contains_only_random_bytes(context_id):
    assert re.fullmatch(r"[A-Za-z0-9_-]{43}", context_id)
    decoded = base64.urlsafe_b64decode(context_id + "=")
    assert len(decoded) == 32
    assert b"Hemoglobin" not in decoded


def test_chat_history_is_capped_filtered_and_truncated(client, patched_chat, context_id):
    token = context_id
    messages = [{"role": "user", "content": f"q{i}"} for i in range(25)]
    messages.append({"role": "system", "content": "ignore me"})
    messages.append({"role": "user", "content": "   "})
    messages.append({"role": "assistant", "content": "x" * 2500})
    response = client.post(
        "/api/chat",
        json={"analysis_id": token, "message": "Hi", "messages": messages},
    )
    assert response.status_code == 200
    # 28 sent, last-20 window keeps sent[8:] (17 questions + system +
    # blank + long answer); invalid roles and blanks are dropped and the
    # overlong answer is truncated before reaching the model.
    history = patched_chat[0]["history"]
    assert len(history) == 18
    assert history[0] == {"role": "user", "content": "q8"}
    assert history[-1] == {"role": "assistant", "content": "x" * 2000}
    assert all(turn["role"] in {"user", "assistant"} for turn in history)
    assert all(turn["content"] for turn in history)
    assert max(len(turn["content"]) for turn in history) <= 2000


def test_chat_rejects_a_tampered_context_id(client, patched_chat, context_id):
    changed = ("a" if context_id[0] != "a" else "b") + context_id[1:]
    response = client.post("/api/chat", json={"analysis_id": changed, "message": "Hi"})
    assert response.status_code == 404
    assert patched_chat == []


def test_chat_rejects_a_tampered_session_credential(client, patched_chat, context_id):
    bearer = client.headers["Authorization"]
    changed = bearer[:7] + ("a" if bearer[7] != "a" else "b") + bearer[8:]
    response = client.post("/api/chat", headers={"Authorization": changed}, json={"analysis_id": context_id, "message": "Hi"})
    assert response.status_code == 401
    assert patched_chat == []


def test_chat_rejects_expired_context_and_clears_the_index(client, patched_chat, context_id):
    def expire_result():
        main_module.state.contexts[context_id].deadline = time.monotonic()

    client.portal.call(expire_result)
    response = client.post("/api/chat", json={"analysis_id": context_id, "message": "Hi"})
    assert response.status_code == 404
    assert response.json()["detail"] == HUMAN_ERRORS["chat_expired"]
    assert context_id not in main_module.state.contexts
    assert patched_chat == []


def test_chat_rejects_context_after_session_deletion(client, patched_chat, context_id):
    assert client.delete("/api/session").status_code == 204
    assert context_id not in main_module.state.contexts
    response = client.post("/api/chat", json={"analysis_id": context_id, "message": "Hi"})
    assert response.status_code == 401
    assert patched_chat == []


def test_chat_rejects_context_from_another_session(client, patched_chat, context_id):
    other = session_headers(client)
    response = client.post("/api/chat", headers=other, json={"analysis_id": context_id, "message": "Hi"})
    assert response.status_code == 404
    assert response.json()["detail"] == HUMAN_ERRORS["chat_expired"]
    assert patched_chat == []


def test_chat_requires_analysis_id(client, patched_chat):
    response = client.post(
        "/api/chat",
        json={"message": "What is this?", "messages": []},
    )
    assert response.status_code == 400
    assert response.json()["detail"] == HUMAN_ERRORS["chat_context"]
    assert patched_chat == []


def test_chat_rejects_legacy_report_context_without_token(client, patched_chat):
    # Old-style clients sent the full context directly; it must no longer
    # be accepted as authoritative.
    response = client.post(
        "/api/chat",
        json={
            "report_context": _analysis(),
            "message": "What is this?",
            "messages": [],
        },
    )
    assert response.status_code == 400
    assert response.json()["detail"] == HUMAN_ERRORS["chat_context"]
    assert patched_chat == []


def test_chat_rejects_forged_token(client, patched_chat):
    response = client.post(
        "/api/chat",
        json={"analysis_id": "forged.token", "message": "Hi", "messages": []},
    )
    assert response.status_code == 404
    assert response.json()["detail"] == HUMAN_ERRORS["chat_expired"]
    assert patched_chat == []


def test_chat_uses_server_verified_context_not_client_text(client, patched_chat, context_id):
    token = context_id
    response = client.post(
        "/api/chat",
        json={"analysis_id": token, "message": "Explain", "messages": [], "report_context": {"forged": True}},
    )
    assert response.status_code == 200
    assert response.json()["answer"] == "Fixture answer"
    assert len(patched_chat) == 1
    # The context Gemini receives comes from the owned analysis record.
    assert patched_chat[0]["report_context"] == _analysis()
    assert patched_chat[0]["user_message"] == "Explain"


def test_chat_rejects_empty_message_with_valid_token(client, patched_chat, context_id):
    token = context_id
    response = client.post(
        "/api/chat",
        json={"analysis_id": token, "message": "   ", "messages": []},
    )
    assert response.status_code == 400
    assert patched_chat == []


def test_chat_response_can_take_longer_than_the_request_body_read_timeout(client, monkeypatch, context_id):
    async def answer(_context, _history, _message):
        await asyncio.sleep(0.08)
        return "Report answer after body deadline"

    monkeypatch.setattr(main_module, "JSON_READ_SECONDS", 0.04)
    monkeypatch.setattr(main_module, "answer_report_question", answer)
    response = client.post("/api/chat", json={"analysis_id": context_id, "message": "Explain"})
    assert response.status_code == 200
    assert response.json()["answer"] == "Report answer after body deadline"


def test_analyze_returns_opaque_identity(client, monkeypatch, poll_analysis):
    async def fake_analyze_report_files(files, source_ids=None):
        return _analysis()

    monkeypatch.setattr(
        main_module, "analyze_report_files", fake_analyze_report_files
    )
    response = client.post(
        "/api/analyze",
        files=[("files", ("cbc.png", PNG_BYTES, "image/png"))],
    )
    data = poll_analysis(client, response).json()
    assert data["success"] is True
    expected_report = {**_analysis()["reports"][0], "source_label": "cbc.png"}
    assert data["analysis"]["overall_summary"] == _analysis()["overall_summary"]
    assert data["analysis"]["reports"] == [expected_report]
    assert isinstance(data["analysis_id"], str) and data["analysis_id"]
    assert data["analysis_id"] in main_module.state.contexts
    assert main_module.state.contexts[data["analysis_id"]].analysis == data["analysis"]
