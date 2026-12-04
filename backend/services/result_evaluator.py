"""Backend-owned, deterministic result classification.

Statuses describe extraction quality or comparison to the printed interval.
They do not indicate diagnosis or clinical significance.
"""

import re
from dataclasses import replace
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
ComparisonStatus = Literal["within_range", "below_range", "above_range", "qualitative", "unable_to_evaluate"]
_DIRECTIONAL_FLAGS = {
    "h": "above_range", "hh": "above_range", "↑": "above_range", "high": "above_range",
    "l": "below_range", "ll": "below_range", "↓": "below_range", "low": "below_range",
    "n": "within_range", "normal": "within_range", "within range": "within_range",
}

_PLACEHOLDERS = frozenset(
    {
        "not shown",
        "not provided",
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
_NUMERIC_PREFIX = re.compile(r"^(?:[<>]=?|[≤≥=])?\s*[+−-]?\s*[\d.,]")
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
    normalized = re.sub(r"\s+", "", value).replace("µ", "u").replace("μ", "u")
    return re.sub(r"l(?=$|[/^·*])", "L", normalized)


def _units_compatible(
    value: ParsedNumber, reference: ParsedInterval, reported_unit: str | None
) -> bool:
    if _unit_key(reference.unit) and not (_unit_key(value.unit) or _unit_key(reported_unit)):
        return False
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


def _compare(
    measurement: Measurement | dict, value: ParsedNumber | None, reference: ParsedInterval | None,
) -> tuple[ComparisonStatus, str]:
    extraction_status = measurement.get("extraction_status", "clear")
    if extraction_status == "missing":
        return "unable_to_evaluate", "value_missing"
    if extraction_status != "clear":
        return "unable_to_evaluate", "value_unreadable"

    raw_value = measurement.get("value")
    raw = "" if raw_value is None else str(raw_value).strip()
    if raw.casefold() in _PLACEHOLDERS:
        return "unable_to_evaluate", "value_unavailable"
    if value is None:
        if _NUMERIC_PREFIX.match(raw) and not _PRESENCE_GRADE.fullmatch(raw):
            return "unable_to_evaluate", "unsupported_measurement"
        return "qualitative", "qualitative"
    if reference is None:
        missing = str(measurement.get("reference_range") or "").strip().casefold() in _PLACEHOLDERS
        return "unable_to_evaluate", "reference_missing" if missing else "unsupported_reference"
    if not _units_compatible(value, reference, measurement.get("unit")):
        return "unable_to_evaluate", "unit_mismatch"
    if _is_below(value, reference):
        return "below_range", "compared"
    if _is_above(value, reference):
        return "above_range", "compared"
    if _is_within(value, reference):
        return "within_range", "compared"
    return "unable_to_evaluate", "overlapping_value"


def _range_position(
    value: ParsedNumber | None, reference: ParsedInterval | None, unit: str | None,
    status: ComparisonStatus,
) -> float | None:
    if (
        value is None or value.operator is not None
        or reference is None or reference.lower is None or reference.upper is None
        or reference.lower >= reference.upper
        or not reference.lower_inclusive or not reference.upper_inclusive
        or not (_unit_key(value.unit) or _unit_key(unit))
    ):
        return None
    if status == "below_range":
        return 0.0
    if status == "above_range":
        return 1.0
    if status == "within_range":
        return float((value.value - reference.lower) / (reference.upper - reference.lower))
    return None


class ComparisonDetails(TypedDict):
    evaluation_status: EvaluationStatus
    comparison_status: ComparisonStatus
    comparison_reason: str
    report_flag: str | None
    flag_conflict: bool
    range_position: float | None


def describe_result(measurement: Measurement | dict) -> ComparisonDetails:
    """Keep report flags independent of the comparison and its visual eligibility."""
    value = parse_numeric_value(measurement.get("value"))
    reference = parse_reference_interval(measurement.get("reference_range"))
    unit = measurement.get("unit")
    if value and value.trailing_flag and _unit_key(value.trailing_flag) in {
        _unit_key(unit), _unit_key(reference.unit if reference else None),
    }:
        value = replace(value, unit=value.trailing_flag, trailing_flag=None)
    comparison, reason = _compare(measurement, value, reference)
    flag = measurement.get("printed_flag")
    if not isinstance(flag, str) or flag.strip().casefold() in _PLACEHOLDERS:
        flag = value.trailing_flag if value else None
    direction = _DIRECTIONAL_FLAGS.get(flag.strip().casefold()) if flag else None
    available = reason not in {"value_missing", "value_unreadable", "value_unavailable"}
    legacy_status = "explicitly_flagged" if flag and available else comparison
    return {
        "evaluation_status": legacy_status,
        "comparison_status": comparison,
        "comparison_reason": reason,
        "report_flag": flag,
        "flag_conflict": direction is not None and reason == "compared" and direction != comparison,
        "range_position": _range_position(value, reference, unit, comparison),
    }


def evaluate_result(measurement: Measurement | dict) -> EvaluationStatus:
    """Return the existing status used by the offline evaluation suite."""
    return describe_result(measurement)["evaluation_status"]
