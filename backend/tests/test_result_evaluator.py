import pytest

from services.result_evaluator import evaluate_result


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


def test_missing_unit_does_not_invent_or_convert_unit_information():
    assert (
        evaluate_result(item("5", "0 - 10", unit="Not shown"))
        == "within_range"
    )
