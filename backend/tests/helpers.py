from io import BytesIO

from PIL import Image


def image_bytes(format="PNG", size=(2, 2)):
    buffer = BytesIO()
    Image.new("RGB", size, "white").save(buffer, format=format)
    return buffer.getvalue()


PNG_BYTES = image_bytes()


class FakeGeminiClient:
    def __init__(self, models):
        self.aio = self
        self.models = models

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_exc):
        return None


def session_headers(client):
    response = client.post("/api/session")
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['session_token']}"}


def issue_context(client, monkeypatch, poll_analysis, analysis):
    async def fake_analyze(_files, _source_ids):
        return analysis

    with monkeypatch.context() as changes:
        changes.setattr("main.analyze_report_files", fake_analyze)
        submission = client.post("/api/analyze", files={"files": ("cbc.png", PNG_BYTES, "image/png")})
        completed = poll_analysis(client, submission)
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"
    return completed.json()["analysis_id"]
