"""Per-file extraction: each document is sent and validated with one source ID.

Processing files individually prevents a value from one report being assigned
to another report. These tests use a fake client only; no network calls.
"""

import asyncio
import re
from types import SimpleNamespace

import pytest

from services import gemini_service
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
        lambda **kwargs: SimpleNamespace(aio=SimpleNamespace(models=FakeModel())),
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


def test_each_file_is_cached_independently(monkeypatch):
    calls = _install_fake_client(monkeypatch)
    files = [(b"first-file", "image/png"), (b"second-file", "image/png")]

    async def invoke():
        await gemini_service.analyze_report_files(files, ["source-1", "source-2"])
        return await gemini_service.analyze_report_files(
            files, ["source-1", "source-2"]
        )

    result = asyncio.run(invoke())

    assert len(calls) == 2
    assert [report["source_id"] for report in result["reports"]] == [
        "source-1",
        "source-2",
    ]
