"""Backend-owned, deterministic result classification.

Statuses describe extraction quality or comparison to the printed interval.
They do not indicate diagnosis or clinical significance.
"""

import re
from typing import Literal, TypedDict

from services.measurement_parser import (
    ParsedInterval,
    ParsedNumber,
    parse_numeric_value,
    parse_reference_interval,
)

EvaluationStatus = Literal[
    "within_range",
    "below_range",
    "above_range",
    "explicitly_flagged",
    "qualitative",
    "unable_to_evaluate",
]

_PLACEHOLDERS = frozenset(
    {
        "not shown",
        "unclear",
        "unreadable",
        "illegible",
        "not legible",
        "n/a",
        "na",
        "-",
        "—",
        "",
    }
)
_NUMERIC_PREFIX = re.compile(r"^[<>=≤≥+-]?\s*[\d.,]")
_PRESENCE_GRADE = re.compile(r"^[1-4]\+$")


class Measurement(TypedDict, total=False):
    value: str
    unit: str
    reference_range: str
    printed_flag: str | None
    extraction_status: str


def _unit_key(value: str | None) -> str | None:
    if value is None or value.strip().casefold() in _PLACEHOLDERS:
        return None
    normalized = re.sub(r"\s+", "", value).casefold()
    return normalized.replace("µ", "u").replace("μ", "u")


def _units_compatible(
    value: ParsedNumber, reference: ParsedInterval, reported_unit: str | None
) -> bool:
    units = [
        _unit_key(unit)
        for unit in (value.unit, reference.unit, reported_unit)
        if unit is not None
    ]
    explicit_units = [unit for unit in units if unit is not None]
    return len(set(explicit_units)) <= 1


def _is_below(value: ParsedNumber, reference: ParsedInterval) -> bool:
    if reference.lower is None:
        return False
    value_upper = value.value if value.operator in ("<", "<=") else value.value
    value_upper_inclusive = value.operator in (None, "<=")
    if value.operator in (">", ">="):
        return False
    if value_upper < reference.lower:
        return True
    return value_upper == reference.lower and not (
        value_upper_inclusive and reference.lower_inclusive
    )


def _is_above(value: ParsedNumber, reference: ParsedInterval) -> bool:
    if reference.upper is None:
        return False
    if value.operator in ("<", "<="):
        return False
    value_lower_inclusive = value.operator in (None, ">=")
    if value.value > reference.upper:
        return True
    return value.value == reference.upper and not (
        value_lower_inclusive and reference.upper_inclusive
    )


def _is_within(value: ParsedNumber, reference: ParsedInterval) -> bool:
    if value.operator in ("<", "<="):
        value_lower = None
        value_lower_inclusive = False
        value_upper = value.value
        value_upper_inclusive = value.operator == "<="
    elif value.operator in (">", ">="):
        value_lower = value.value
        value_lower_inclusive = value.operator == ">="
        value_upper = None
        value_upper_inclusive = False
    else:
        value_lower = value_upper = value.value
        value_lower_inclusive = value_upper_inclusive = True

    if reference.lower is not None:
        if value_lower is None or value_lower < reference.lower:
            return False
        if (
            value_lower == reference.lower
            and value_lower_inclusive
            and not reference.lower_inclusive
        ):
            return False
    if reference.upper is not None:
        if value_upper is None or value_upper > reference.upper:
            return False
        if (
            value_upper == reference.upper
            and value_upper_inclusive
            and not reference.upper_inclusive
        ):
            return False
    return True


def evaluate_result(measurement: Measurement | dict) -> EvaluationStatus:
    """Return a status from the extracted fields without changing their raw text."""
    if measurement.get("extraction_status", "clear") != "clear":
        return "unable_to_evaluate"

    raw_value = measurement.get("value")
    if raw_value is None or str(raw_value).strip().casefold() in _PLACEHOLDERS:
        return "unable_to_evaluate"

    parsed_value = parse_numeric_value(raw_value)
    printed_flag = measurement.get("printed_flag")
    if (
        isinstance(printed_flag, str)
        and printed_flag.strip()
        and printed_flag.strip().casefold() not in _PLACEHOLDERS
    ) or (parsed_value is not None and parsed_value.trailing_flag is not None):
        return "explicitly_flagged"

    if parsed_value is None:
        if _PRESENCE_GRADE.fullmatch(str(raw_value).strip()):
            return "qualitative"
        if _NUMERIC_PREFIX.match(str(raw_value).strip()):
            return "unable_to_evaluate"
        return "qualitative"

    reference_range = measurement.get("reference_range")
    parsed_range = parse_reference_interval(reference_range)
    if parsed_range is None or not _units_compatible(
        parsed_value, parsed_range, measurement.get("unit")
    ):
        return "unable_to_evaluate"

    if _is_below(parsed_value, parsed_range):
        return "below_range"
    if _is_above(parsed_value, parsed_range):
        return "above_range"
    if _is_within(parsed_value, parsed_range):
        return "within_range"
    return "unable_to_evaluate"
