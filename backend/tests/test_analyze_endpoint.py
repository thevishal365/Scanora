from pathlib import Path
import asyncio

import pytest

import main as main_module
from tests.helpers import PNG_BYTES, image_bytes

FIXTURE_PDF = (Path(__file__).parent / "fixtures" / "sample.pdf").read_bytes()
MAX_FILE_BYTES = 10 * 1024 * 1024

JPEG_BYTES = image_bytes("JPEG")
PDF_BYTES = FIXTURE_PDF
TEXT_BYTES = b"hello world, definitely not a pdf"


@pytest.fixture()
def patched_analyze(monkeypatch):
    calls = []

    async def fake_analyze_report_files(files, source_ids=None):
        calls.append(files)
        return {
            "overall_summary": "Fixture summary",
            "reports": [
                {
                    "source_id": "source-1",
                    "report_name": "Test Report",
                    "summary": "Fixture summary",
                    "key_findings": ["Fixture finding"],
                    "important_values": [],
                    "simple_explanation": "Fixture explanation",
                }
            ],
        }

    monkeypatch.setattr(main_module, "analyze_report_files", fake_analyze_report_files)
    return calls


def test_valid_png(client, patched_analyze, poll_analysis):
    response = client.post(
        "/api/analyze",
        files=[("files", ("cbc.png", PNG_BYTES, "image/png"))],
    )
    result = poll_analysis(client, response)
    assert result.json()["success"] is True
    assert len(patched_analyze) == 1
    assert len(patched_analyze[0]) == 1


def test_analyze_returns_task_before_background_work_finishes(client, monkeypatch, poll_analysis):
    async def delayed_analysis(files, source_ids=None):
        await asyncio.sleep(0.1)
        return {
            "overall_summary": "Fixture summary",
            "reports": [
                {
                    "source_id": "source-1",
                    "report_name": "Test Report",
                    "summary": "Fixture summary",
                    "key_findings": [],
                    "important_values": [],
                    "simple_explanation": "Fixture explanation",
                }
            ],
        }

    monkeypatch.setattr(main_module, "analyze_report_files", delayed_analysis)
    response = client.post(
        "/api/analyze",
        files=[("files", ("cbc.png", PNG_BYTES, "image/png"))],
    )
    assert response.status_code == 202
    assert response.json()["status"] == "queued"

    status = client.post("/api/analyze/status", json={"task_id": response.json()["task_id"]})
    assert status.status_code == 200
    assert status.json()["status"] == "processing"
    assert poll_analysis(client, response).json()["status"] == "completed"


def test_unknown_analysis_task_returns_404(client):
    response = client.post("/api/analyze/status", json={"task_id": "not-a-task"})
    assert response.status_code == 404


def test_prune_analysis_tasks_expires_records_at_ttl_boundary(monkeypatch):
    from config import Settings
    from session_state import SessionState

    clock = [1000.0]
    monkeypatch.setattr("session_state.time.monotonic", lambda: clock[0])
    state = SessionState(Settings(execution_seconds=10, result_seconds=30))
    owner = state.session(state.create_session())
    expired_running = state.reserve(owner)
    stale_result = state.reserve(owner)
    state.tasks[expired_running].status = "processing"
    state.tasks[expired_running].deadline = clock[0] + state.settings.execution_seconds
    state.finish(state.tasks[stale_result], "completed", analysis={})
    clock[0] += 10
    state.prune()
    assert state.tasks[expired_running].status == "expired"
    assert state.tasks[stale_result].status == "completed"
    clock[0] += 19
    recent = state.reserve(owner)
    clock[0] += 1
    state.prune()
    assert stale_result not in state.tasks
    assert state.tasks[recent].status == "queued"


def test_valid_pdf(client, patched_analyze, poll_analysis):
    response = client.post(
        "/api/analyze",
        files=[("files", ("report.pdf", PDF_BYTES, "application/pdf"))],
    )
    assert poll_analysis(client, response).json()["success"] is True
    assert len(patched_analyze[0]) == 1
    assert patched_analyze[0][0] == (PDF_BYTES, "application/pdf")


def test_mixed_jpg_png_pdf_in_one_request(client, patched_analyze, poll_analysis):
    response = client.post(
        "/api/analyze",
        files=[
            ("files", ("a.jpg", JPEG_BYTES, "image/jpeg")),
            ("files", ("b.png", PNG_BYTES, "image/png")),
            ("files", ("c.pdf", PDF_BYTES, "application/pdf")),
        ],
    )
    assert poll_analysis(client, response).json()["success"] is True
    assert len(patched_analyze[0]) == 3


def test_renamed_pdf_is_rejected(client, patched_analyze):
    response = client.post(
        "/api/analyze",
        files=[("files", ("fake.pdf", TEXT_BYTES, "application/pdf"))],
    )
    assert response.status_code == 400
    assert "not a valid" in response.json()["detail"]
    assert patched_analyze == []


def test_docx_is_rejected(client, patched_analyze):
    response = client.post(
        "/api/analyze",
        files=[
            (
                "files",
                ("notes.docx", b"fake", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
            )
        ],
    )
    assert response.status_code == 400
    assert "Word documents are not supported" in response.json()["detail"]
    assert patched_analyze == []


def test_exact_10mb_pdf_is_accepted(client, patched_analyze, poll_analysis):
    payload = PDF_BYTES + b"\x00" * (MAX_FILE_BYTES - len(PDF_BYTES))
    assert len(payload) == MAX_FILE_BYTES
    response = client.post(
        "/api/analyze",
        files=[("files", ("big.pdf", payload, "application/pdf"))],
    )
    assert poll_analysis(client, response).status_code == 200
    assert len(patched_analyze[0]) == 1


def test_over_10mb_png_is_rejected(client, patched_analyze):
    payload = PNG_BYTES + b"\x00" * (MAX_FILE_BYTES - len(PNG_BYTES) + 1)
    assert len(payload) == MAX_FILE_BYTES + 1
    response = client.post(
        "/api/analyze",
        files=[("files", ("huge.png", payload, "image/png"))],
    )
    assert response.status_code == 413
    assert "10 MB or smaller" in response.json()["detail"]
    assert patched_analyze == []


def test_over_10mb_pdf_is_rejected(client, patched_analyze):
    payload = PDF_BYTES + b"\x00" * (MAX_FILE_BYTES - len(PDF_BYTES) + 1)
    assert len(payload) == MAX_FILE_BYTES + 1
    response = client.post(
        "/api/analyze",
        files=[("files", ("huge.pdf", payload, "application/pdf"))],
    )
    assert response.status_code == 413
    assert "10 MB or smaller" in response.json()["detail"]
    assert patched_analyze == []


def test_no_files_is_rejected(client, patched_analyze):
    response = client.post("/api/analyze")
    assert response.status_code == 400
    assert patched_analyze == []
