"""Per-file extraction: each document is sent and validated with one source ID.

Processing files individually prevents a value from one report being assigned
to another report. These tests use a fake client only; no network calls.
"""

import asyncio
import re
from types import SimpleNamespace

import pytest

from services import gemini_service
from tests.helpers import FakeGeminiClient
from services.analysis_schema import GeminiServiceError

SOURCE_PATTERN = re.compile(r'source_id "([^"]+)"')


def _analysis(source_id: str, value: str = "13.2"):
    return {
        "overall_summary": f"Summary for {source_id}.",
        "reports": [
            {
                "source_id": source_id,
                "report_name": "CBC",
                "summary": "Summary",
                "key_findings": [],
                "important_values": [
                    {
                        "name": "Hemoglobin",
                        "value": value,
                        "unit": "g/dL",
                        "reference_range": "13.0 - 17.0",
                        "page": 1,
                        "extraction_status": "clear",
                        "printed_flag": None,
                        "evidence_text": f"Hemoglobin {value} g/dL",
                    }
                ],
                "simple_explanation": "Explanation",
            }
        ],
    }


def _install_fake_client(monkeypatch, response_source_id=None):
    calls = []

    class FakeModel:
        async def generate_content(self, **kwargs):
            instruction = kwargs["contents"][0].text
            match = SOURCE_PATTERN.search(instruction)
            assert match, "instruction must name the file's source ID"
            source_id = match.group(1)
            calls.append(
                {
                    "source_id": source_id,
                    "instruction": instruction,
                    "part_count": len(kwargs["contents"]),
                }
            )
            return SimpleNamespace(
                parsed=_analysis(response_source_id or source_id)
            )

    monkeypatch.setattr(
        gemini_service.genai,
        "Client",
        lambda **kwargs: FakeGeminiClient(FakeModel()),
    )
    monkeypatch.setattr(
        gemini_service, "_settings", lambda: ("test-api-key", "test-model")
    )
    return calls


def test_multiple_files_are_extracted_individually_and_combined_in_order(monkeypatch):
    calls = _install_fake_client(monkeypatch)

    result = asyncio.run(
        gemini_service.analyze_report_files(
            [(b"first-file", "image/png"), (b"second-file", "image/png")],
            ["source-1", "source-2"],
        )
    )

    assert len(calls) == 2
    assert [call["source_id"] for call in calls] == ["source-1", "source-2"]
    assert 'one file with source_id "source-1"' in calls[0]["instruction"]
    assert 'one file with source_id "source-2"' in calls[1]["instruction"]
    # One instruction part plus exactly one attached file per call.
    assert [call["part_count"] for call in calls] == [2, 2]

    assert [report["source_id"] for report in result["reports"]] == [
        "source-1",
        "source-2",
    ]
    assert [report["important_values"][0]["value"] for report in result["reports"]] == [
        "13.2",
        "13.2",
    ]
    assert result["overall_summary"] == (
        "Summary for source-1.\n\nSummary for source-2."
    )
    assert result["warnings"] == []


def test_wrongly_attributed_report_fails_the_whole_request(monkeypatch):
    _install_fake_client(monkeypatch, response_source_id="source-2")

    with pytest.raises(GeminiServiceError) as raised:
        asyncio.run(
            gemini_service.analyze_report_files(
                [(b"first-file", "image/png")], ["source-1"]
            )
        )

    assert raised.value.code == "invalid_response"


@pytest.mark.parametrize(
    "source_ids",
    [["source-1"], ["source-1", "source-1"], ["source-1", " "]],
)
def test_invalid_source_id_lists_fail_before_provider_call(monkeypatch, source_ids):
    monkeypatch.setattr(
        gemini_service,
        "_settings",
        lambda: pytest.fail("invalid source IDs must fail before provider setup"),
    )
    with pytest.raises(GeminiServiceError) as raised:
        asyncio.run(
            gemini_service.analyze_report_files(
                [(b"first-file", "image/png"), (b"second-file", "image/png")],
                source_ids,
            )
        )
    assert raised.value.code == "invalid_response"


def test_repeated_batch_calls_gemini_for_each_file(monkeypatch):
    calls = _install_fake_client(monkeypatch)
    files = [(b"first-file", "image/png"), (b"second-file", "image/png")]

    async def invoke():
        await gemini_service.analyze_report_files(files, ["source-1", "source-2"])
        return await gemini_service.analyze_report_files(
            files, ["source-1", "source-2"]
        )

    result = asyncio.run(invoke())

    assert len(calls) == 4
    assert [report["source_id"] for report in result["reports"]] == [
        "source-1",
        "source-2",
    ]


def test_parallel_reports_preserve_order_and_survive_one_invalid_response(monkeypatch):
    active = peak = 0
    started = []

    class FakeModel:
        async def generate_content(self, **kwargs):
            nonlocal active, peak
            source_id = SOURCE_PATTERN.search(kwargs["contents"][0].text).group(1)
            active += 1
            peak = max(peak, active)
            started.append(source_id)
            try:
                await asyncio.sleep(0.02 if source_id == "source-1" else 0.001)
                return SimpleNamespace(parsed=_analysis("wrong-source" if source_id == "source-2" else source_id))
            finally:
                active -= 1

    monkeypatch.setattr(gemini_service.genai, "Client", lambda **_: FakeGeminiClient(FakeModel()))
    monkeypatch.setattr(gemini_service, "_settings", lambda: ("synthetic", "mock"))
    result = asyncio.run(gemini_service.analyze_report_files([(b"mock", "image/png")] * 3))
    assert peak == 2
    assert started == ["source-1", "source-2", "source-3"]
    assert [report["source_id"] for report in result["reports"]] == ["source-1", "source-3"]
    assert result["failed_reports"] == [{"source_id": "source-2", "error_code": "invalid_response"}]


def test_concurrent_analyses_share_attempt_limit_and_release_after_cancel(monkeypatch):
    monkeypatch.setenv("SCANORA_REPORT_CONCURRENCY", "2")
    monkeypatch.setenv("SCANORA_PROVIDER_CONCURRENCY", "2")
    monkeypatch.setattr(gemini_service, "_settings", lambda: ("synthetic", "mock"))

    async def invoke():
        active = peak = 0
        two_started = asyncio.Event()
        release = asyncio.Event()

        class FakeModel:
            async def generate_content(self, **kwargs):
                nonlocal active, peak
                active += 1
                peak = max(peak, active)
                if active == 2:
                    two_started.set()
                source_id = SOURCE_PATTERN.search(kwargs["contents"][0].text).group(1)
                try:
                    await release.wait()
                    return SimpleNamespace(parsed=_analysis(source_id))
                finally:
                    active -= 1

        monkeypatch.setattr(gemini_service.genai, "Client", lambda **_: FakeGeminiClient(FakeModel()))
        files = [(b"synthetic", "image/png")] * 3
        first = asyncio.create_task(gemini_service.analyze_report_files(files))
        await asyncio.wait_for(two_started.wait(), 1)
        second = asyncio.create_task(gemini_service.analyze_report_files(files))
        await asyncio.sleep(0)
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        release.set()
        assert len((await asyncio.wait_for(second, 1))["reports"]) == 3
        assert peak == 2 and active == 0

    asyncio.run(invoke())


def test_batch_quota_failure_prevents_the_waiting_report_from_dispatching(monkeypatch):
    monkeypatch.setenv("SCANORA_REPORT_CONCURRENCY", "2")
    monkeypatch.setenv("SCANORA_PROVIDER_CONCURRENCY", "1")
    monkeypatch.setattr(gemini_service, "_settings", lambda: ("synthetic", "mock"))
    requests = []

    class QuotaError(Exception):
        code = 429

    class FakeModel:
        async def generate_content(self, **kwargs):
            requests.append(kwargs)
            await asyncio.sleep(0.01)
            raise QuotaError

    monkeypatch.setattr(gemini_service.genai, "Client", lambda **_: FakeGeminiClient(FakeModel()))
    with pytest.raises(GeminiServiceError, match="quota"):
        asyncio.run(gemini_service.analyze_report_files([(b"synthetic", "image/png")] * 3))
    assert len(requests) == 1


@pytest.mark.parametrize(("finish_reason", "expected"), [("MAX_TOKENS", "invalid_response"), ("SAFETY", "policy_blocked")])
def test_truncated_or_policy_blocked_structured_payload_is_not_published(monkeypatch, finish_reason, expected):
    requests = []

    class FakeModel:
        async def generate_content(self, **kwargs):
            requests.append(kwargs)
            return SimpleNamespace(parsed=_analysis("source-1"), candidates=[SimpleNamespace(finish_reason=finish_reason)])

    monkeypatch.setattr(gemini_service.genai, "Client", lambda **_: FakeGeminiClient(FakeModel()))
    monkeypatch.setattr(gemini_service, "_settings", lambda: ("synthetic", "mock"))
    with pytest.raises(GeminiServiceError, match=expected):
        asyncio.run(gemini_service.analyze_report_files([(b"synthetic", "image/png")]))
    assert len(requests) == 1
