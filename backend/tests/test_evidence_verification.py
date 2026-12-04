from services.document_text import DocumentText, PageText
from services.evidence_verification import verify_measurement


def measurement(**changes):
    return {"name": "Analyte A", "value": "<5.00", "unit": "mg/dL", "reference_range": "0 – 6",
            "page": 1, "printed_flag": "L", "extraction_status": "clear", **changes}


def document(*pages):
    return DocumentText(tuple(PageText(index, text) for index, text in enumerate(pages, 1)))


def test_matches_one_complete_row_without_using_provider_evidence():
    result = verify_measurement(measurement(evidence_text="Unrelated text"), document("Analyte A | <5.0 | mg/dL | 0 - 6 | L"))
    assert result["status"] == "source_matched"
    assert result["evidence_text"] == "Analyte A | <5.0 | mg/dL | 0 - 6 | L"
    assert result["fields"]["page"] == "matched"


def test_number_from_another_row_cannot_confirm_wrong_qualifier_unit_or_range():
    result = verify_measurement(measurement(), document("Analyte A | 5.00 | mg/L | 0 - 7 | L\nAnalyte B | <5.00 | mg/dL | 0 - 6 | L"))
    assert result["status"] == "source_conflict"
    assert {key for key, state in result["fields"].items() if state == "conflict"} == {"value", "unit", "reference_range"}


def test_detects_wrong_page_only_with_unique_independent_support():
    row = "Analyte A | <5.0 | mg/dL | 0 - 6 | L"
    result = verify_measurement(measurement(), document("Unrelated page", row))
    assert result["status"] == "source_conflict"
    assert result["page"] == 2
    partial = verify_measurement(measurement(page=None), document(row))
    assert partial["status"] == "partially_matched"


def test_duplicate_and_wrapped_rows_are_not_verified():
    row = "Analyte A | <5.0 | mg/dL | 0 - 6 | L"
    assert verify_measurement(measurement(), document(row + "\n" + row))["status"] == "not_independently_verified"
    assert verify_measurement(measurement(), document("Analyte A\n<5.0 | mg/dL | 0 - 6 | L"))["status"] == "not_independently_verified"
    assert verify_measurement(measurement(), DocumentText(reason="image_no_ocr"))["status"] == "verification_unavailable"


def test_pdf_page_count_can_disprove_attribution_without_readable_text():
    result = verify_measurement(measurement(page=2), DocumentText(reason="no_native_text", page_count=1))
    assert result["status"] == "source_conflict"
    assert result["fields"]["page"] == "conflict"
    assert result["evidence_text"] is None
