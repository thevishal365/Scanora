"""Schema v2: provenance, abstention metadata, and tolerant per-value validation.

These tests pin the server-side contract only. They do not claim how Gemini
behaves; the prompt asks for the same fields, and validation is the binding
check.
"""

import json
import re

import pytest

from services.analysis_schema import (
    EXTRACTION_CLEAR,
    EXTRACTION_MISSING,
    EXTRACTION_UNREADABLE,
    MISSING_FIELD_LABEL,
    AnalysisResult,
    GeminiServiceError,
    ImportantValue,
    USER_INSTRUCTION,
    validate_analysis_payload,
)


def _value(**overrides):
    value = {
        "name": "Hemoglobin",
        "value": "11.2",
        "unit": "g/dL",
        "reference_range": "13.0 - 17.0",
    }
    value.update(overrides)
    return value


def _payload(*values, source_id="source-1"):
    return {
        "overall_summary": "Summary",
        "reports": [
            {
                "source_id": source_id,
                "report_name": "CBC",
                "summary": "Summary",
                "key_findings": [],
                "important_values": list(values),
                "simple_explanation": "Explanation",
            }
        ],
    }


def _values(cleaned, report_index=0):
    return cleaned["reports"][report_index]["important_values"]


def test_page_attribution_is_preserved_one_based():
    cleaned = validate_analysis_payload(_payload(_value(page=2)))
    assert _values(cleaned)[0]["page"] == 2
    # Digit strings are coerced; booleans and non-positive pages are rejected.
    assert (
        _values(validate_analysis_payload(_payload(_value(page="3"))))[0]["page"] == 3
    )
    assert (
        _values(validate_analysis_payload(_payload(_value(page=True))))[0]["page"]
        is None
    )
    assert (
        _values(validate_analysis_payload(_payload(_value(page=0))))[0]["page"] is None
    )


def test_invalid_page_is_dropped_with_an_explicit_warning():
    cleaned = validate_analysis_payload(_payload(_value(page="second page")))
    assert _values(cleaned)[0]["page"] is None
    assert any(
        "invalid page number" in warning and "Hemoglobin" in warning
        for warning in cleaned["warnings"]
    )


def test_missing_page_attribution_is_reported_once_per_report():
    cleaned = validate_analysis_payload(_payload(_value()))
    assert _values(cleaned)[0]["page"] is None
    page_warnings = [
        warning for warning in cleaned["warnings"] if "page attribution" in warning
    ]
    assert len(page_warnings) == 1


def test_unreadable_value_is_marked_and_warned():
    cleaned = validate_analysis_payload(
        _payload(_value(value="Unclear", extraction_status="unreadable"))
    )
    value = _values(cleaned)[0]
    assert value["extraction_status"] == EXTRACTION_UNREADABLE
    assert value["value"] == "Unclear"
    assert any("unreadable" in warning for warning in cleaned["warnings"])


def test_missing_value_status_is_preserved():
    cleaned = validate_analysis_payload(
        _payload(_value(value="Not shown", extraction_status="missing"))
    )
    value = _values(cleaned)[0]
    assert value["extraction_status"] == EXTRACTION_MISSING
    assert value["value"] == MISSING_FIELD_LABEL
    assert any("no result is shown" in warning for warning in cleaned["warnings"])


def test_legacy_unclear_value_infers_unreadable_status():
    cleaned = validate_analysis_payload(_payload(_value(value="Unclear")))
    assert _values(cleaned)[0]["extraction_status"] == EXTRACTION_UNREADABLE


def test_clear_status_is_default_for_a_readable_value():
    cleaned = validate_analysis_payload(_payload(_value()))
    assert _values(cleaned)[0]["extraction_status"] == EXTRACTION_CLEAR


def test_incorrect_source_attribution_still_fails():
    with pytest.raises(GeminiServiceError):
        validate_analysis_payload(_payload(_value()), ["source-1", "source-2"])
    with pytest.raises(GeminiServiceError):
        validate_analysis_payload(_payload(_value(), source_id="source-9"), ["source-1"])
    duplicate_sources = _payload(_value())
    duplicate_sources["reports"].append(duplicate_sources["reports"][0])
    with pytest.raises(GeminiServiceError):
        validate_analysis_payload(duplicate_sources, ["source-1", "source-2"])


def test_identical_test_names_in_different_reports_stay_with_their_source():
    payload = _payload(_value(value="5.8", page=1))
    payload["reports"].append(
        {
            "source_id": "source-2",
            "report_name": "Follow-up CBC",
            "summary": "Summary",
            "key_findings": [],
            "important_values": [_value(value="2.1", page=1)],
            "simple_explanation": "Explanation",
        }
    )
    cleaned = validate_analysis_payload(payload, ["source-1", "source-2"])
    assert _values(cleaned, 0)[0]["value"] == "5.8"
    assert _values(cleaned, 1)[0]["value"] == "2.1"


def test_duplicate_values_are_not_collapsed():
    cleaned = validate_analysis_payload(
        _payload(
            _value(value="11.2", page=1),
            _value(value="11.4", page=2),
        )
    )
    values = _values(cleaned)
    assert len(values) == 2
    assert [value["page"] for value in values] == [1, 2]
    assert [value["value"] for value in values] == ["11.2", "11.4"]


def test_printed_flags_are_preserved_verbatim_and_never_inferred():
    cleaned = validate_analysis_payload(
        _payload(
            _value(printed_flag="H"),
            _value(name="Free T4", printed_flag="  HH  ", reference_range="> 1.8"),
            _value(name="TSH", printed_flag="↑"),
            _value(name="Potassium", printed_flag="   "),
        )
    )
    values = _values(cleaned)
    assert values[0]["printed_flag"] == "H"
    assert values[1]["printed_flag"] == "HH"
    assert values[2]["printed_flag"] == "↑"
    assert values[3]["printed_flag"] is None


def test_evidence_text_is_preserved_and_blank_becomes_null():
    cleaned = validate_analysis_payload(
        _payload(
            _value(evidence_text="Hemoglobin 11.2 g/dL 13.0 - 17.0 L"),
            _value(name="WBC", evidence_text="   "),
        )
    )
    values = _values(cleaned)
    assert values[0]["evidence_text"] == "Hemoglobin 11.2 g/dL 13.0 - 17.0 L"
    assert values[1]["evidence_text"] is None


def test_original_units_and_reference_ranges_are_not_normalized():
    cleaned = validate_analysis_payload(
        _payload(
            _value(unit="x10^3/µL", reference_range="13,0 – 17,0"),
        )
    )
    value = _values(cleaned)[0]
    assert value["unit"] == "x10^3/µL"
    assert value["reference_range"] == "13,0 – 17,0"


def test_legacy_payload_without_v2_fields_still_validates():
    legacy = _payload(_value())
    cleaned = validate_analysis_payload(legacy)
    value = _values(cleaned)[0]
    assert value["name"] == "Hemoglobin"
    assert value["value"] == "11.2"
    assert value["unit"] == "g/dL"
    assert value["reference_range"] == "13.0 - 17.0"
    assert value["page"] is None
    assert value["extraction_status"] == EXTRACTION_CLEAR
    assert value["printed_flag"] is None
    assert value["evidence_text"] is None


def test_malformed_values_do_not_discard_valid_siblings():
    payload = _payload(
        _value(name="Glucose", value="92", page=1),
        "not-an-object",
        {"name": "Creatinine", "value": "  "},
        _value(name="Sodium", value="139", page=1),
    )
    cleaned = validate_analysis_payload(payload)
    values = _values(cleaned)
    assert [value["name"] for value in values] == ["Glucose", "Sodium"]
    assert any("not an object" in warning for warning in cleaned["warnings"])
    assert any("no test name or result" in warning for warning in cleaned["warnings"])


def test_missing_page_and_evidence_are_reported_per_value():
    cleaned = validate_analysis_payload(_payload(_value(), _value(name="WBC")))
    provenance_warnings = [
        warning
        for warning in cleaned["warnings"]
        if "attribution is missing" in warning or "evidence text is missing" in warning
    ]
    assert len(provenance_warnings) == 4


def test_malformed_optional_metadata_keeps_the_value_and_warns():
    cleaned = validate_analysis_payload(
        _payload(
            _value(
                page="first",
                printed_flag=["H"],
                evidence_text={"line": "Hemoglobin"},
            )
        )
    )
    value = _values(cleaned)[0]
    assert value["name"] == "Hemoglobin"
    assert value["value"] == "11.2"
    assert value["page"] is None
    assert value["printed_flag"] is None
    assert value["evidence_text"] is None
    assert any("invalid page number" in warning for warning in cleaned["warnings"])
    assert any("malformed printed_flag" in warning for warning in cleaned["warnings"])
    assert any("malformed evidence_text" in warning for warning in cleaned["warnings"])


def test_prompt_example_matches_the_response_schema():
    match = re.search(
        r'"important_values": \[\s*(\{.*?\})\s*\]', USER_INSTRUCTION, re.DOTALL
    )
    assert match, "USER_INSTRUCTION must show an important_values example"
    example = json.loads(match.group(1))
    assert set(example) == set(ImportantValue.model_fields)

    assert {"overall_summary", "reports"} <= set(AnalysisResult.model_fields)
    assert {
        "page",
        "extraction_status",
        "printed_flag",
        "evidence_text",
    } <= set(ImportantValue.model_fields)
