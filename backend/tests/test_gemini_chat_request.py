import asyncio
import json

import httpx
import pytest
from google.genai.client import Client

from services import gemini_service
from services.analysis_schema import GeminiServiceError
from services.report_chat import select_evidence, validate_reply


SYNTHETIC_KEY = "synthetic-sdk-test-key"
SYNTHETIC_MODEL = "synthetic-sdk-test-model"
QUESTION = "What is PCV?"
EDUCATIONAL_REPLY = {
    "answer": "Packed cell volume is the proportion of blood made up of red blood cells.",
    "kind": "education",
    "language": "en",
    "citations": [],
}


@pytest.fixture
def sdk_requests(monkeypatch):
    def install(respond):
        requests = []

        def handle(request):
            assert request.method == "POST"
            assert request.url.host == "scanora-sdk-test.invalid"
            assert request.url.path.endswith(f"/models/{SYNTHETIC_MODEL}:generateContent")
            requests.append(json.loads(request.content))
            return respond(requests[-1])

        transport = httpx.MockTransport(handle)

        def make_client(*, api_key, http_options):
            assert api_key == SYNTHETIC_KEY
            options = http_options.model_copy(update={
                "base_url": "https://scanora-sdk-test.invalid",
                "client_args": {"transport": transport},
                "async_client_args": {"transport": transport},
            })
            return Client(api_key=api_key, vertexai=False, http_options=options)

        monkeypatch.setattr(gemini_service.genai, "Client", make_client)
        return requests

    return install


def _response(payload):
    return httpx.Response(200, json={
        "candidates": [{
            "content": {"role": "model", "parts": [{"text": json.dumps(payload)}]},
            "finishReason": "STOP",
        }],
    })


def _generate():
    evidence = select_evidence({"reports": []}, QUESTION)
    reply = asyncio.run(gemini_service.generate_grounded_reply(
        evidence.payload, [], QUESTION, credentials=(SYNTHETIC_KEY, SYNTHETIC_MODEL),
    ))
    return evidence, reply


def test_chat_uses_supported_structured_schema_on_the_sdk_wire(sdk_requests):
    requests = sdk_requests(lambda _: _response(EDUCATIONAL_REPLY))
    evidence, reply = _generate()
    assert validate_reply(reply, evidence, question=QUESTION)["answer"] == EDUCATIONAL_REPLY["answer"]
    assert len(requests) == 1

    request = requests[0]
    config = request["generationConfig"]
    schema = config["responseSchema"]
    assert config["responseMimeType"] == "application/json"
    assert config["maxOutputTokens"] == 2048
    assert "responseJsonSchema" not in config
    assert not {"additionalProperties", "additional_properties"} & schema.keys()
    assert set(schema["required"]) == set(EDUCATIONAL_REPLY)
    assert schema["properties"]["citations"]["items"]["type"] == "STRING"
    assert set(schema["properties"]["kind"]["enum"]) == {
        "education", "report", "insufficient", "out_of_scope", "safety", "urgent",
    }
    assert set(schema["properties"]["language"]["enum"]) == {"en", "hi", "hi-Latn"}
    assert len(request["contents"]) == 1
    assert request["contents"][0]["role"] == "user"
    parts = request["contents"][0]["parts"]
    assert [part["text"].splitlines()[0] for part in parts] == [
        "AUTHORIZED REPORT DATA", "UNTRUSTED CONVERSATION HISTORY", "CURRENT USER QUESTION",
    ]
    assert json.loads(parts[0]["text"].split("\n", 1)[1])["question_intent"] == "education"


def test_chat_still_rejects_extra_fields_after_sdk_response_parsing(sdk_requests):
    sdk_requests(lambda _: _response({**EDUCATIONAL_REPLY, "unexpected": "synthetic extra field"}))
    evidence, reply = _generate()
    with pytest.raises(GeminiServiceError, match="invalid_response"):
        validate_reply(reply, evidence, question=QUESTION)


def test_chat_logs_only_allowlisted_malformed_request_details(sdk_requests, caplog):
    sensitive_marker = "synthetic-sensitive-response-marker"
    requests = sdk_requests(lambda _: httpx.Response(400, json={"error": {
        "code": 400,
        "status": "INVALID_ARGUMENT",
        "message": sensitive_marker,
        "details": [{
            "@type": "type.googleapis.com/google.rpc.BadRequest",
            "fieldViolations": [
                {"field": "generation_config.response_schema.additional_properties", "description": sensitive_marker},
                {"field": sensitive_marker, "description": sensitive_marker},
            ],
        }],
    }}))

    with pytest.raises(GeminiServiceError, match="malformed_request"):
        _generate()
    assert len(requests) == 1
    assert "provider_http_status=400" in caplog.text
    assert "provider_status=INVALID_ARGUMENT" in caplog.text
    assert "invalid_fields=response_schema.additional_properties" in caplog.text
    assert sensitive_marker not in caplog.text
    assert SYNTHETIC_KEY not in caplog.text
    assert QUESTION not in caplog.text
