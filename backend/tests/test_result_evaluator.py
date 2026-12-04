import pytest

from services.result_evaluator import describe_result, evaluate_result


def item(value, reference_range, **overrides):
    return {
        "value": value,
        "unit": "mg/dL",
        "reference_range": reference_range,
        "extraction_status": "clear",
        "printed_flag": None,
        **overrides,
    }


@pytest.mark.parametrize(
    ("value", "reference_range", "status"),
    [
        ("5", "5 - 10", "within_range"),
        ("10", "5 - 10", "within_range"),
        ("4.9", "5 - 10", "below_range"),
        ("10.1", "5 - 10", "above_range"),
        ("<5", "5 - 10", "below_range"),
        (">10", "5 - 10", "above_range"),
        ("<=5", "5 - 10", "unable_to_evaluate"),
        (">=5", "5 - 10", "unable_to_evaluate"),
        ("5", "<5", "above_range"),
        ("5", ">=5", "within_range"),
        ("-2", "-2 - 0", "within_range"),
        ("11,25", "10 - 12", "within_range"),
        ("1 000.5", "1000 - 1001", "within_range"),
    ],
)
def test_result_status_for_numeric_and_censored_boundaries(value, reference_range, status):
    assert evaluate_result(item(value, reference_range)) == status


def test_raw_value_is_not_changed_by_evaluation():
    measurement = item("< 5.00 mg/dL", "5 - 10")
    original = measurement["value"]
    assert evaluate_result(measurement) == "below_range"
    assert measurement["value"] == original


@pytest.mark.parametrize(
    "value", ["Positive", "Trace", "1+", "Negative", "Reactive", "non-reactive"]
)
def test_qualitative_results_are_not_assumed_abnormal(value):
    assert evaluate_result(item(value, "Not shown")) == "qualitative"


def test_explicit_reported_flag_is_preserved_as_flagged_status():
    assert (
        evaluate_result(item("5", "0 - 10", printed_flag="H"))
        == "explicitly_flagged"
    )
    assert evaluate_result(item("5 H", "0 - 10")) == "explicitly_flagged"


@pytest.mark.parametrize(
    "measurement",
    [
        item("5", "0 - 10", extraction_status="unreadable"),
        item("5", "0 - 10", extraction_status="missing"),
        item("Unclear", "0 - 10"),
        item("5", "see note"),
        item("5", "Not shown"),
        item("1,234", "1000 - 2000"),
        item("5", "0 - 10 mmol/L"),
        item("5 mmol/L", "0 - 10", unit="mg/dL"),
    ],
)
def test_insufficient_or_incompatible_data_is_not_compared(measurement):
    assert evaluate_result(measurement) == "unable_to_evaluate"


def test_units_are_compared_conservatively_without_conversion():
    compatible = item("5 µmol/L", "0 - 10", unit="umol/L")
    incompatible = item("5 mg/dL", "0 - 10 mmol/L", unit="mg/dL")
    assert evaluate_result(compatible) == "within_range"
    assert evaluate_result(incompatible) == "unable_to_evaluate"


def test_units_distinguish_metric_prefix_case_and_accept_litre_spellings():
    compatible = item("5 µmol/l", "0 - 10 µmol/L", unit="umol/L")
    incompatible = item("5 mmol/L", "0 - 10 Mmol/L", unit="mmol/L")
    assert evaluate_result(compatible) == "within_range"
    assert describe_result(incompatible)["comparison_reason"] == "unit_mismatch"
    assert describe_result(incompatible)["range_position"] is None


def test_missing_unit_does_not_invent_or_convert_unit_information():
    assert (
        evaluate_result(item("5", "0 - 10", unit="Not shown"))
        == "within_range"
    )


@pytest.mark.parametrize(
    ("value", "reference", "flag", "status", "conflict", "position"),
    [
        ("18.10", "12.0 – 16.0", "L", "above_range", True, 1),
        ("5 H", "5 - 10", None, "within_range", True, 0),
        ("-2", "-4 - 0", None, "within_range", False, 0.5),
        ("10", "5 - 10", None, "within_range", False, 1),
        ("1e3", "5 - 10", None, "above_range", False, 1),
        ("1e-200", "0 - 2e-200", None, "within_range", False, 0.5),
        ("1e250", "5 - 10", "H", "above_range", False, 1),
        ("0", "-2 - 0", "N", "within_range", False, 1),
        ("0", "1 - 2", "N", "below_range", True, 0),
        ("5", "5 - 5", None, "within_range", False, None),
        ("5", "<5", None, "above_range", False, None),
        ("<5", "5 - 10", None, "below_range", False, None),
        ("5", "0 - 10 mmol/L", None, "unable_to_evaluate", False, None),
        ("5", "0 - 10 or 15 - 20", None, "unable_to_evaluate", False, None),
        ("Reactive", "Not shown", "*", "qualitative", False, None),
    ],
)
def test_comparison_metadata_and_position(value, reference, flag, status, conflict, position):
    evaluation = describe_result(item(value, reference, printed_flag=flag))
    assert evaluation["comparison_status"] == status
    assert evaluation["flag_conflict"] is conflict
    assert evaluation["range_position"] == position


def test_comparison_reasons_keep_missing_unreadable_and_unit_mismatch_separate():
    assert describe_result(item("5", "Not shown"))["comparison_reason"] == "reference_missing"
    assert describe_result(item("Unclear", "0 - 10", extraction_status="unreadable"))["comparison_reason"] == "value_unreadable"
    assert describe_result(item("5", "0 - 10 mmol/L"))["comparison_reason"] == "unit_mismatch"
    assert describe_result(item("5", "0 - 10", unit="Not shown"))["range_position"] is None


def test_inline_litre_unit_is_not_used_as_an_inferred_low_flag():
    result = describe_result(item("5 L", "4 - 8", unit="L"))
    assert result["report_flag"] is None
    assert result["comparison_status"] == "within_range"
    assert not result["flag_conflict"]


def test_explicit_interval_unit_resolves_a_litre_suffix():
    result = describe_result(item("5 L", "4 - 8 L", unit="Not shown"))
    assert result["report_flag"] is None
    assert result["comparison_status"] == "within_range"


@pytest.mark.parametrize(("value", "reference"), [("5 approx", "4 - 8"), ("5", "4 - 8 estimated"), ("5", "4 - 8 Adult")])
def test_numeric_qualifiers_are_not_treated_as_units(value, reference):
    result = describe_result(item(value, reference, unit="Not shown"))
    assert result["comparison_status"] == "unable_to_evaluate"
    assert result["range_position"] is None


def test_unicode_minus_is_compared_without_rewriting_printed_text():
    value = item("−1.2", "−2.0 – 2.0")
    assert describe_result(value)["comparison_status"] == "within_range"
    assert value["value"] == "−1.2"


@pytest.mark.parametrize(("value", "reference", "expected"), [
    ("5", "(5, 8]", "below_range"),
    ("8", "[5, 8)", "above_range"),
    ("5", "[5, 8]", "within_range"),
    ("6", "(5; 8)", "within_range"),
    ("5", "(5, 5]", "unable_to_evaluate"),
    ("5", "[5,8]", "unable_to_evaluate"),
])
def test_explicit_interval_boundaries_and_ambiguous_separators(value, reference, expected):
    result = describe_result(item(value, reference))
    assert result["comparison_status"] == expected
    if "(" in reference or ")" in reference:
        assert result["range_position"] is None
