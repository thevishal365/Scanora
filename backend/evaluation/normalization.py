"""Deterministic canonicalisation for evaluation scoring.

These helpers decide whether two extracted fields describe the same thing. They
are intentionally conservative: no unit conversion, no synonym/ontology lookup,
and no clinical interpretation. Name matching is case/punctuation/whitespace
only, so an abbreviation such as "Hgb" vs "Hemoglobin" counts as a miss unless
the dataset records an explicit ground-truth name.
"""

import re
import unicodedata
from decimal import Decimal, InvalidOperation

from services.analysis_schema import MISSING_FIELD_LABEL

# "Not shown" is the production sentinel. "Unclear" is also treated as a
# placeholder for field-presence scoring; the ambiguity metric separately
# checks whether the model abstained where the report was unreadable.
PLACEHOLDER_LABELS = frozenset(
    {
        MISSING_FIELD_LABEL.casefold(),
        "not provided",
        "unclear",
        "n/a",
        "na",
        "-",
        "—",
        "",
    }
)

PRESENCE_GRADE = re.compile(r"(^|[^0-9])[1-4]\+")
LEADING_OPERATOR = re.compile(r"^\s*(<=|>=|<|>|≤|≥)?\s*(-?\d+(?:\.\d+)?)")
RANGE_BETWEEN = re.compile(
    r"(-?\d+(?:\.\d+)?)\s*(?:-|–|—|to)\s*(-?\d+(?:\.\d+)?)",
    re.IGNORECASE,
)
RANGE_SINGLE = re.compile(r"^\s*(<=|>=|<|>|≤|≥)\s*(-?\d+(?:\.\d+)?)")


def is_placeholder(value) -> bool:
    return str(value if value is not None else "").strip().casefold() in PLACEHOLDER_LABELS


def normalize_name(value) -> str:
    """Case/punctuation/whitespace-insensitive test name."""
    text = unicodedata.normalize("NFKC", str(value or "")).casefold()
    text = "".join(char if char.isalnum() else " " for char in text)
    return " ".join(text.split())


def normalize_text(value) -> str:
    """Case/whitespace-insensitive qualitative text, punctuation preserved."""
    text = unicodedata.normalize("NFKC", str(value or "")).casefold().strip()
    return re.sub(r"\s+", " ", text)


def canonical_unit(value) -> str:
    if is_placeholder(value):
        return ""
    text = unicodedata.normalize("NFKC", str(value)).casefold()
    text = (
        text.replace("µ", "u")
        .replace("μ", "u")
        .replace("×", "x")
        .replace("·", "")
    )
    return "".join(char for char in text if not char.isspace())


def normalize_operator(operator: str | None) -> str | None:
    if operator == "≤":
        return "<="
    if operator == "≥":
        return ">="
    return operator or None


def parse_value(value):
    """Return ("missing", None) | ("numeric", (Decimal, operator)) | ("text", str)."""
    if value is None:
        return ("missing", None)
    raw = str(value).strip()
    if is_placeholder(raw):
        return ("missing", None)

    # Presence grades such as "1+" are qualitative, never the number 1.
    if PRESENCE_GRADE.search(raw):
        return ("text", normalize_text(raw))

    match = LEADING_OPERATOR.match(raw)
    if match:
        try:
            number = Decimal(match.group(2))
        except InvalidOperation:
            pass
        else:
            return ("numeric", (number, normalize_operator(match.group(1))))

    return ("text", normalize_text(raw))


def values_equal(gold, predicted) -> bool:
    gold_kind, gold_value = parse_value(gold)
    predicted_kind, predicted_value = parse_value(predicted)
    if gold_kind != predicted_kind:
        return False
    return gold_value == predicted_value


def units_equal(gold, predicted) -> bool:
    return canonical_unit(gold) == canonical_unit(predicted)


def parse_reference_range(value):
    """Return None | ("numeric", (min, min_inc, max, max_inc)) | ("text", str).

    Mirrors the reference shapes the frontend can evaluate: two-sided ranges,
    single-sided inequalities, and plain qualitative text. A bare number such as
    "5" is kept as text because the production parser does not treat it as a
    usable interval.
    """
    if value is None:
        return None
    raw = str(value).strip()
    if is_placeholder(raw):
        return None

    between = RANGE_BETWEEN.search(raw)
    if between:
        try:
            low = Decimal(between.group(1))
            high = Decimal(between.group(2))
        except InvalidOperation:
            pass
        else:
            return ("numeric", (low, True, high, True))

    single = RANGE_SINGLE.match(raw)
    if single:
        try:
            bound = Decimal(single.group(2))
        except InvalidOperation:
            pass
        else:
            operator = normalize_operator(single.group(1))
            if operator in ("<", "<="):
                return ("numeric", (None, True, bound, operator == "<="))
            return ("numeric", (bound, operator == ">=", None, True))

    return ("text", normalize_text(raw))


def ranges_equal(gold, predicted) -> bool:
    gold_range = parse_reference_range(gold)
    predicted_range = parse_reference_range(predicted)
    if gold_range is None or predicted_range is None:
        return gold_range is None and predicted_range is None
    if gold_range[0] != predicted_range[0]:
        return False
    return gold_range[1] == predicted_range[1]
