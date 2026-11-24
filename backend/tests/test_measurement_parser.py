from decimal import Decimal

import pytest

from services.measurement_parser import (
    parse_numeric_value,
    parse_reference_interval,
)


@pytest.mark.parametrize(
    ("raw", "number", "operator", "unit"),
    [
        ("12.50 mg/dL", "12.50", None, "mg/dL"),
        ("-0.25", "-0.25", None, None),
        ("< 5 mmol/L", "5", "<", "mmol/L"),
        ("≥1,25 %", "1.25", ">=", "%"),
        ("1,234.56", "1234.56", None, None),
        ("1.234,56", "1234.56", None, None),
        ("1 234.5", "1234.5", None, None),
        (".5", "0.5", None, None),
    ],
)
def test_numeric_formats_preserve_censoring_and_raw_text(raw, number, operator, unit):
    parsed = parse_numeric_value(raw)
    assert parsed is not None
    assert parsed.raw == raw
    assert parsed.value == Decimal(number)
    assert parsed.operator == operator
    assert parsed.unit == unit


@pytest.mark.parametrize("raw", ["1,234", "1.234", "1,23,4", "not a number", ""])
def test_ambiguous_or_malformed_numeric_values_are_rejected(raw):
    assert parse_numeric_value(raw) is None


def test_trailing_printed_flag_is_not_mistaken_for_a_unit():
    parsed = parse_numeric_value("11.2 H")
    assert parsed is not None
    assert parsed.value == Decimal("11.2")
    assert parsed.trailing_flag == "H"
    assert parsed.unit is None


@pytest.mark.parametrize(
    ("raw", "lower", "lower_inclusive", "upper", "upper_inclusive", "unit"),
    [
        ("5 - 10", "5", True, "10", True, None),
        ("-2.5 to 0.5 %", "-2.5", True, "0.5", True, "%"),
        ("<5 mg/dL", None, False, "5", False, "mg/dL"),
        (">= 5", "5", True, None, False, None),
        ("≤ 10", None, False, "10", True, None),
    ],
)
def test_reference_intervals_parse_bounds_and_units(
    raw, lower, lower_inclusive, upper, upper_inclusive, unit
):
    parsed = parse_reference_interval(raw)
    assert parsed is not None
    assert parsed.lower == (Decimal(lower) if lower is not None else None)
    assert parsed.lower_inclusive is lower_inclusive
    assert parsed.upper == (Decimal(upper) if upper is not None else None)
    assert parsed.upper_inclusive is upper_inclusive
    assert parsed.unit == unit


@pytest.mark.parametrize("raw", ["see note", "10 - 5", "5 - 10 - 15", "1,234 - 2,000"])
def test_malformed_or_ambiguous_intervals_are_rejected(raw):
    assert parse_reference_interval(raw) is None
