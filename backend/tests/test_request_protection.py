import asyncio
from io import BytesIO
from threading import Event

import httpx
import pytest
from pypdf import PdfWriter

import main
from config import load_settings
from report_upload import HUMAN_ERRORS
from tests.helpers import PNG_BYTES, image_bytes


def test_production_requires_https_origins_and_a_provider_key(monkeypatch):
    monkeypatch.setenv("SCANORA_ENV", "production")
    monkeypatch.setenv("SCANORA_ALLOWED_ORIGINS", "http://scanora.example")
    with pytest.raises(RuntimeError, match="SCANORA_ALLOWED_ORIGINS"):
        load_settings()
    monkeypatch.setenv("SCANORA_ALLOWED_ORIGINS", "https://scanora.example")
    assert not load_settings().provider_enabled
    monkeypatch.setenv("SCANORA_PROVIDER_ENABLED", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        load_settings()
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-key")
    monkeypatch.setenv("GEMINI_MODEL", "synthetic-model")
    assert load_settings().origins == ("https://scanora.example",)


def test_cors_allows_configured_origin_and_bearer_header_without_cookies(client):
    headers = {"Access-Control-Request-Method": "DELETE",
               "Access-Control-Request-Headers": "authorization,content-type,x-scanora-task"}
    allowed_origin = main.settings.origins[0]
    allowed = client.options("/api/session", headers={**headers, "Origin": allowed_origin})
    assert allowed.status_code == 200
    assert allowed.headers["Access-Control-Allow-Origin"] == allowed_origin
    assert "Access-Control-Allow-Credentials" not in allowed.headers
    denied = client.options("/api/session", headers={**headers, "Origin": "https://other.example"})
    assert denied.status_code == 400
    assert "Access-Control-Allow-Origin" not in denied.headers


def test_declared_body_limit_is_enforced_before_parsing(client):
    response = client.post("/api/analyze", content=b"", headers={"Content-Length": str(main.MAX_UPLOAD_REQUEST + 1)})
    assert response.status_code == 413
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json()["detail"] == HUMAN_ERRORS["total_too_large"]


def test_streaming_multipart_body_is_capped_without_content_length(monkeypatch):
    monkeypatch.setattr(main, "MAX_UPLOAD_REQUEST", 256)

    async def exercise():
        async with main.app.router.lifespan_context(main.app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://test") as client:
                session = await client.post("/api/session")

                async def chunks():
                    yield b'--unit\r\nContent-Disposition: form-data; name="files"; filename="test.png"\r\n\r\n'
                    yield bytes(200)
                    yield b"\r\n--unit--\r\n"

                response = await client.post("/api/analyze", content=chunks(), headers={
                    "Authorization": f"Bearer {session.json()['session_token']}",
                    "Content-Type": "multipart/form-data; boundary=unit",
                })
                assert "content-length" not in response.request.headers
                assert response.status_code == 413
                assert response.json()["detail"] == HUMAN_ERRORS["total_too_large"]

    asyncio.run(exercise())


def test_request_rejects_unauthorized_json_before_reading_the_body():
    async def exercise():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://test") as client:
            async def unread_body():
                pytest.fail("An unauthenticated request must not be read.")
                yield b""

            response = await client.post("/api/chat", content=unread_body(), headers={"Content-Type": "application/json"})
            assert response.status_code == 401

    asyncio.run(exercise())


def test_incomplete_multipart_is_rejected_after_a_valid_file(client):
    body = (b'--unit\r\nContent-Disposition: form-data; name="files"; filename="report.png"\r\n'
            b'Content-Type: image/png\r\n\r\n' + PNG_BYTES + b'\r\n--unit\r\n')
    response = client.post("/api/analyze", content=body, headers={"Content-Type": "multipart/form-data; boundary=unit"})
    assert response.status_code == 400
    assert response.json()["detail"] == HUMAN_ERRORS["malformed"]


@pytest.mark.parametrize("filename,mime,magic", [
    ("synthetic-private.png", "image/png", b"\x89PNG\r\n\x1a\n"),
    ("synthetic-private.jpg", "image/jpeg", b"\xff\xd8\xff"),
    ("synthetic-private.pdf", "application/pdf", b"%PDF-1.7\n"),
])
def test_signature_alone_is_insufficient_and_diagnostics_redact_filename(client, caplog, filename, mime, magic):
    private_data = b"synthetic-patient-identifier"
    response = client.post("/api/analyze", files={"files": (filename, magic + private_data, mime)})
    assert response.status_code == 400
    assert response.json()["detail"] == HUMAN_ERRORS["not_image"]
    assert filename not in response.text + caplog.text
    assert private_data.decode() not in response.text + caplog.text


def test_mime_mismatch_and_image_dimension_limit(client):
    response = client.post("/api/analyze", files={"files": ("report.png", PNG_BYTES, "image/jpeg")})
    assert response.status_code == 400
    assert response.json()["detail"] == HUMAN_ERRORS["unsupported"]
    image = image_bytes(size=(12_001, 1))
    response = client.post("/api/analyze", files={"files": ("report.png", image, "image/png")})
    assert response.status_code == 413
    assert response.json()["detail"] == HUMAN_ERRORS["complex_file"]


def test_pdf_page_limit(client):
    writer = PdfWriter()
    for _ in range(101):
        writer.add_blank_page(width=20, height=20)
    with BytesIO() as buffer:
        writer.write(buffer)
        report = buffer.getvalue()
    response = client.post("/api/analyze", files={"files": ("report.pdf", report, "application/pdf")})
    assert response.status_code == 413
    assert response.json()["detail"] == HUMAN_ERRORS["complex_file"]


def test_repeated_cancellation_does_not_release_running_parser(monkeypatch):
    started = Event()
    release = Event()

    def inspect(_content, _mime):
        started.set()
        assert release.wait(2)

    monkeypatch.setattr(main, "inspect_report", inspect)

    async def exercise():
        inspection = asyncio.create_task(main.inspect_upload(PNG_BYTES, "image/png"))
        try:
            assert await asyncio.to_thread(started.wait, 1)
            for _ in range(2):
                inspection.cancel()
                await asyncio.sleep(0)
                assert not inspection.done()
        finally:
            release.set()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(inspection, 1)

    asyncio.run(exercise())
