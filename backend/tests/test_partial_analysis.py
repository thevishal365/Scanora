import main
from tests.helpers import PNG_BYTES, image_bytes, session_headers


def test_retry_one_failed_report_preserves_order_and_requires_the_same_file(client, monkeypatch, poll_analysis):
    calls = []
    chat_contexts = []

    async def analyze(files, source_ids):
        calls.append(source_ids)
        reports = [{"source_id": source_id, "summary": source_id, "important_values": []} for source_id in source_ids]
        if len(reports) == 2:
            return {"reports": reports[:1], "overall_summary": "Synthetic", "warnings": [],
                    "failed_reports": [{"source_id": "source-2", "error_code": "invalid_response"}]}
        return {"reports": reports, "overall_summary": "Retried", "warnings": []}

    async def answer(context, _history, _question):
        chat_contexts.append(context)
        return "Synthetic answer."

    monkeypatch.setattr(main, "analyze_report_files", analyze)
    monkeypatch.setattr(main, "answer_report_question", answer)
    second = image_bytes(size=(3, 3))
    submitted = client.post("/api/analyze", files=[
        ("files", ("first.png", PNG_BYTES, "image/png")), ("files", ("second.png", second, "image/png")),
    ])
    previous = poll_analysis(client, submitted).json()
    assert previous["status"] == "partially_completed"
    assert previous["progress"] == {"total": 2, "queued": 0, "processing": 0, "completed": 1, "failed": 1,
                                    "cancelled": 0, "expired": 0}
    assert previous["analysis"]["failed_reports"][0]["source_label"] == "second.png"
    assert client.post("/api/chat", json={
        "analysis_id": previous["analysis_id"], "message": "Question", "messages": [],
    }).status_code == 200
    assert chat_contexts[0]["unprocessed_report_count"] == 1
    assert "failed_reports" not in chat_contexts[0]
    headers = {"X-Scanora-Retry-Task": previous["task_id"], "X-Scanora-Retry-Source": "source-2"}
    other = {**headers, **session_headers(client)}
    assert client.post("/api/analyze", headers=other, files={"files": ("second.png", second, "image/png")}).status_code == 404
    assert client.post("/api/analyze", headers=headers, files={"files": ("second.png", PNG_BYTES, "image/png")}).status_code == 409
    retried = client.post("/api/analyze", headers=headers, files={"files": ("renamed.png", second, "image/png")})
    current = poll_analysis(client, retried).json()
    assert current["analysis_id"] != previous["analysis_id"]
    assert current["status"] == "completed"
    assert current["expires_in_seconds"] <= previous["expires_in_seconds"]
    assert [report["source_label"] for report in current["analysis"]["reports"]] == ["first.png", "second.png"]
    assert calls == [["source-1", "source-2"], ["source-2"]]
    recovered = client.post("/api/analyze", headers=headers, files={"files": ("second.png", second, "image/png")})
    assert recovered.status_code == 202
    assert recovered.json()["task_id"] == current["task_id"]
    assert len(calls) == 2
    assert client.post("/api/analyze/delete", json={"task_id": previous["task_id"]}).status_code == 204
    assert client.post("/api/chat", json={"analysis_id": previous["analysis_id"], "message": "Question", "messages": []}).status_code == 404
    assert client.post("/api/analyze/status", json={"task_id": current["task_id"]}).json()["status"] == "completed"
