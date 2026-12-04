import asyncio
from io import BytesIO
from threading import Barrier, Event
from types import SimpleNamespace

import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject

from evaluation.live import authorized_workload
from evaluation.source_fixtures import make_document
from evaluation.source_runner import run_offline
from report_upload import HUMAN_ERRORS, inspect_report
from services.document_text import acquire_text


def test_source_evaluation_has_explicit_denominators_and_no_live_usage():
    result = run_offline()
    assert result["provider_requests"] == 0
    assert result["provider_usage"] is None
    assert result["counts"]["gold"] == 12
    assert result["metrics"]["measurement_recall"]["numerator"] == 11
    assert result["metrics"]["verification_precision"] == {"numerator": 3, "denominator": 3, "rate": 1}
    assert result["metrics"]["verification_recall"]["denominator"] == 4
    assert result["metrics"]["conflict_recall"]["numerator"] == 2
    assert result["metrics"]["appropriate_abstention"]["numerator"] == 4
    assert result["verification_states"]["partially_matched"] == 1


def test_native_page_provenance_and_document_limits(monkeypatch):
    pages = (("First page",), ("Second page",))
    pdf, mime = make_document("native", pages)
    document = acquire_text(pdf, mime)
    assert [(item.page, item.text.strip()) for item in document.pages] == [(1, "First page"), (2, "Second page")]
    monkeypatch.setattr("services.document_text.MAX_TEXT_PAGES", 1)
    bounded = acquire_text(pdf, mime)
    assert len(bounded.pages) == 1 and not bounded.complete
    assert bounded.reason == "text_inspection_limit"


def test_native_processing_distinguishes_scan_corruption_encryption_and_empty():
    scanned, mime = make_document("scanned")
    assert acquire_text(scanned, mime).reason == "no_native_text"
    empty, mime = make_document("native", ((),))
    assert acquire_text(empty, mime).reason == "no_native_text"
    assert acquire_text(b"%PDF-broken", mime).reason == "invalid_pdf_text"
    encrypted, mime = make_document("native", (("Synthetic",),), password="synthetic")
    assert acquire_text(encrypted, mime).reason == "encrypted_pdf"
    assert inspect_report(encrypted, mime) == HUMAN_ERRORS["encrypted_pdf"]


@pytest.mark.parametrize("drawing", [
    b"BT /F1 8 Tf -200 700 Td (Synthetic evidence) Tj ET",
    b"1 g BT /F1 8 Tf 48 700 Td (Synthetic evidence) Tj ET",
    b"BT /F1 8 Tf 48 700 Td (Synthetic evidence) Tj ET 0 0 612 792 re f",
])
def test_visually_uncertain_pdf_text_is_ineligible_as_evidence(drawing):
    pdf, mime = make_document("native", (("Synthetic",),))
    writer = PdfWriter(clone_from=PdfReader(BytesIO(pdf)))
    stream = DecodedStreamObject()
    stream.set_data(drawing)
    writer.pages[0][NameObject("/Contents")] = writer._add_object(stream)
    buffer = BytesIO()
    writer.write(buffer)
    result = acquire_text(buffer.getvalue(), mime)
    assert not result.pages
    assert result.reason == "unsupported_text_structure"


def test_cancelled_pdf_awaitables_keep_admission_closed_until_real_work_exits(monkeypatch):
    from services import document_text

    started, release = Barrier(3), Event()

    def blocking_parser(*_):
        started.wait(timeout=2)
        release.wait(2)
        return document_text.DocumentText()

    monkeypatch.setattr(document_text, "acquire_text", blocking_parser)

    async def invoke():
        first = asyncio.create_task(document_text.acquire_report_text(b"first", "application/pdf"))
        second = asyncio.create_task(document_text.acquire_report_text(b"second", "application/pdf"))
        try:
            await asyncio.sleep(0)
            await asyncio.to_thread(started.wait, 1)
            first.cancel()
            second.cancel()
            await asyncio.gather(first, second, return_exceptions=True)
            result = await document_text.acquire_report_text(b"next", "application/pdf")
            assert result.reason == "text_inspection_busy"
        finally:
            release.set()
            await asyncio.gather(first, second, return_exceptions=True)

    asyncio.run(invoke())


def test_live_workload_requires_separate_credentials_and_a_bounded_opt_in():
    limits = SimpleNamespace(authorized=True, max_requests=2, max_documents=2, max_bytes=100_000)
    environment = {"GEMINI_API_KEY": "inherited", "GEMINI_MODEL": "inherited"}
    with pytest.raises(ValueError, match="authorization"):
        authorized_workload(limits, environment)
    environment["SCANORA_ENABLE_LIVE_EVALUATION"] = "1"
    with pytest.raises(ValueError, match="dedicated"):
        authorized_workload(limits, environment)
    environment.update(SCANORA_EVAL_GEMINI_API_KEY="synthetic", SCANORA_EVAL_GEMINI_MODEL="mock")
    assert len(authorized_workload(limits, environment)[-1]) == 2
    limits.max_requests = 1
    with pytest.raises(ValueError, match="one request per"):
        authorized_workload(limits, environment)
    limits.max_requests = 2
    limits.max_bytes = 1
    with pytest.raises(ValueError, match="byte cap"):
        authorized_workload(limits, environment)
