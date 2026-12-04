"""Conservative parsers for printed numeric measurements and intervals."""

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Literal

ComparisonOperator = Literal["<", "<=", ">", ">="]

_NUMBER = (
    r"[+-]?(?:"
    r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|"
    r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|"
    r"\d{1,3}(?:[ '’]\d{3})+(?:[.,]\d+)?|"
    r"\d+(?:[.,]\d+)?|"
    r"[.,]\d+"
    r")(?:[eE][+-]?\d{1,3})?"
)
_VALUE_PATTERN = re.compile(
    rf"^\s*(?P<operator><=|>=|<|>|≤|≥)?\s*(?P<number>{_NUMBER})(?P<suffix>.*?)\s*$"
)
_TWO_SIDED_PATTERN = re.compile(
    rf"^\s*(?P<lower>{_NUMBER})\s*(?:-|–|—|to)\s*"
    rf"(?P<upper>{_NUMBER})(?P<suffix>.*?)\s*$",
    re.IGNORECASE,
)
_BRACKET_INTERVAL_PATTERN = re.compile(
    rf"^\s*(?P<left>\[|\()\s*(?P<lower>{_NUMBER})\s*(?:;|,\s+)\s*"
    rf"(?P<upper>{_NUMBER})\s*(?P<right>\]|\))(?P<suffix>.*?)\s*$"
)
_SINGLE_SIDED_PATTERN = re.compile(
    rf"^\s*(?P<operator><=|>=|<|>|≤|≥)\s*(?P<number>{_NUMBER})"
    rf"(?P<suffix>.*?)\s*$"
)
_TRAILING_FLAG_PATTERN = re.compile(r"^(HH|LL|H|L|\*|↑|↓)$", re.IGNORECASE)
_AMBIGUOUS_SEPARATOR_PATTERN = re.compile(r"^[+-]?\d{1,3}[.,]\d{3}$")
_UNIT_SUFFIX_PATTERN = re.compile(r"[A-Za-zµμ%°][A-Za-z0-9µμ%°/·^.* -]*")
_EXPONENT_SUFFIX = re.compile(r"^e(?:[+-]?\d+)?(?:\s|$)", re.IGNORECASE)
_UNCERTAIN_SUFFIX = re.compile(
    r"\b(?:approx(?:imate(?:ly)?)?|estimated|about|unclear|unknown|adults?|children|pediatric|"
    r"males?|females?|pregnant|pregnancy|fasting|nonfasting|age|years?|weeks?|trimester)\b",
    re.IGNORECASE,
)
_EXTRA_INTERVAL_BOUND_PATTERN = re.compile(
    rf"(?:-|–|—|\bto\b)\s*{_NUMBER}", re.IGNORECASE
)


@dataclass(frozen=True)
class ParsedNumber:
    raw: str
    value: Decimal
    operator: ComparisonOperator | None
    unit: str | None
    trailing_flag: str | None


@dataclass(frozen=True)
class ParsedInterval:
    raw: str
    lower: Decimal | None
    lower_inclusive: bool
    upper: Decimal | None
    upper_inclusive: bool
    unit: str | None


def _decimal(text: str) -> Decimal | None:
    """Parse common decimal/grouping styles without guessing ambiguous tokens."""
    token = text.strip().replace("’", "'")
    mantissa, exponent_marker, exponent = token.lower().partition("e")
    token = mantissa
    sign = ""
    if token[:1] in ("+", "-"):
        sign, token = token[0], token[1:]
    if not token:
        return None

    if " " in token or "'" in token:
        grouped = re.fullmatch(
            r"\d{1,3}(?:[ ']\d{3})+(?:[.,]\d+)?", token
        )
        if grouped is None:
            return None
        token = re.sub(r"[ ']", "", token)

    if "," in token and "." in token:
        decimal_separator = "," if token.rfind(",") > token.rfind(".") else "."
        grouping_separator = "." if decimal_separator == "," else ","
        integer, fraction = token.rsplit(decimal_separator, 1)
        groups = integer.split(grouping_separator)
        if (
            not fraction.isdigit()
            or len(groups) < 2
            or not groups[0].isdigit()
            or not 1 <= len(groups[0]) <= 3
            or any(not group.isdigit() or len(group) != 3 for group in groups[1:])
        ):
            return None
        normalized = "".join(groups) + "." + fraction
    elif "," in token or "." in token:
        separator = "," if "," in token else "."
        groups = token.split(separator)
        if len(groups) > 2:
            if (
                not groups[0].isdigit()
                or not 1 <= len(groups[0]) <= 3
                or any(not group.isdigit() or len(group) != 3 for group in groups[1:])
            ):
                return None
            normalized = "".join(groups)
        else:
            integer, fraction = groups
            if not fraction.isdigit() or (integer and not integer.isdigit()):
                return None
            if (
                integer
                and integer != "0"
                and len(integer) <= 3
                and len(fraction) == 3
            ):
                return None
            normalized = (integer or "0") + "." + fraction
    else:
        if not token.isdigit():
            return None
        normalized = token

    try:
        result = Decimal(sign + normalized + exponent_marker + exponent)
    except InvalidOperation:
        return None
    return result if result.is_finite() else None


def _operator(value: str | None) -> ComparisonOperator | None:
    if value == "≤":
        return "<="
    if value == "≥":
        return ">="
    return value


def _split_suffix(suffix: str) -> tuple[str | None, str | None]:
    suffix = suffix.strip()
    flag_match = _TRAILING_FLAG_PATTERN.fullmatch(suffix)
    flag = flag_match.group(1) if flag_match else None
    if flag_match:
        suffix = ""
    return suffix or None, flag


def parse_numeric_value(raw: object) -> ParsedNumber | None:
    """Parse a printed value while retaining its raw text and any censoring."""
    if isinstance(raw, bool) or raw is None:
        return None
    text = str(raw).strip()
    match = _VALUE_PATTERN.fullmatch(text.replace("−", "-"))
    if not match:
        return None
    number_text = match.group("number")
    if _AMBIGUOUS_SEPARATOR_PATTERN.fullmatch(number_text):
        return None
    number = _decimal(number_text)
    if number is None:
        return None
    unit, trailing_flag = _split_suffix(match.group("suffix"))
    if unit is not None and (
        _UNIT_SUFFIX_PATTERN.fullmatch(unit) is None
        or _EXPONENT_SUFFIX.match(unit) or _UNCERTAIN_SUFFIX.search(unit)
    ):
        return None
    return ParsedNumber(
        raw=text,
        value=number,
        operator=_operator(match.group("operator")),
        unit=unit,
        trailing_flag=trailing_flag,
    )


def parse_reference_interval(raw: object) -> ParsedInterval | None:
    """Parse one-sided or two-sided printed intervals; reject malformed bounds."""
    if raw is None:
        return None
    text = str(raw).strip()
    if not text or text.casefold() in {
        "not shown",
        "not provided",
        "unclear",
        "n/a",
        "na",
        "-",
        "—",
    }:
        return None

    normalized = text.replace("−", "-")
    single = _SINGLE_SIDED_PATTERN.fullmatch(normalized)
    if single:
        number_text = single.group("number")
        if _AMBIGUOUS_SEPARATOR_PATTERN.fullmatch(number_text):
            return None
        bound = _decimal(number_text)
        if bound is None:
            return None
        suffix = single.group("suffix").strip()
        if suffix and (
            _UNIT_SUFFIX_PATTERN.fullmatch(suffix) is None
            or _EXPONENT_SUFFIX.match(suffix)
            or _UNCERTAIN_SUFFIX.search(suffix)
            or _EXTRA_INTERVAL_BOUND_PATTERN.search(suffix)
        ):
            return None
        unit = suffix or None
        operator = _operator(single.group("operator"))
        if operator in ("<", "<="):
            return ParsedInterval(
                text, None, False, bound, operator == "<=", unit
            )
        return ParsedInterval(
            text, bound, operator == ">=", None, False, unit
        )

    two_sided = _BRACKET_INTERVAL_PATTERN.fullmatch(normalized) or _TWO_SIDED_PATTERN.fullmatch(normalized)
    if two_sided:
        lower_text = two_sided.group("lower")
        upper_text = two_sided.group("upper")
        if any(
            _AMBIGUOUS_SEPARATOR_PATTERN.fullmatch(value)
            for value in (lower_text, upper_text)
        ):
            return None
        lower = _decimal(lower_text)
        upper = _decimal(upper_text)
        groups = two_sided.groupdict()
        lower_inclusive = groups.get("left") != "("
        upper_inclusive = groups.get("right") != ")"
        if (lower is None or upper is None or lower > upper
                or (lower == upper and not (lower_inclusive and upper_inclusive))):
            return None
        suffix = two_sided.group("suffix").strip()
        # A unit between two bounds is unsupported; do not silently discard it.
        if suffix and (
            _UNIT_SUFFIX_PATTERN.fullmatch(suffix) is None
            or _EXPONENT_SUFFIX.match(suffix)
            or _UNCERTAIN_SUFFIX.search(suffix)
            or _EXTRA_INTERVAL_BOUND_PATTERN.search(suffix)
        ):
            return None
        return ParsedInterval(text, lower, lower_inclusive, upper, upper_inclusive, suffix or None)
    return None
