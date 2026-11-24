"""Python port of the frontend attention rules in ``needsAttention.js``.

The production classifier runs in the browser. Evaluation needs the same
decision offline, so this module mirrors the documented rules for:

* explicit abnormal wording / H, L, HH, LL, *, arrow markers and 1+..4+ grades;
* explicit normal/negative wording (negations win over their second half);
* numeric comparison against two-sided and single-sided reference ranges,
  including censored values such as "<0.1".

It is a separate implementation, not the production code. The test suite pins
the same edge cases as ``needsAttention.test.js``; update both together if the
frontend rules change.

Only ``value_needs_attention`` is used by the evaluation metrics. The helpers
exist to keep the port readable and reviewable against the JavaScript source.
"""

import re

MISSING_RANGE_LABELS = frozenset(
    {"not provided", "not shown", "unclear", "n/a", "na", "-", "—", ""}
)

ABNORMAL_WORDS = re.compile(
    r"\b(abnormal|high|low|positive|critical|flagged|panic|elevated|decreased|"
    r"increased|reactive|present|detected|trace)\b",
    re.IGNORECASE,
)

REASSURING_WORDS = re.compile(
    r"\b(negative|normal|absent|not detected|not reactive|non-?reactive|"
    r"within normal( limits)?)\b",
    re.IGNORECASE,
)

ABNORMAL_MARKERS = re.compile(r"(?:\bH\b|\bL\b|\bHH\b|\bLL\b|\*|↑|↓)")
PRESENCE_GRADE = re.compile(r"(^|[^0-9])[1-4]\+")
LEADING_OPERATOR = re.compile(r"^(<=|>=|<|>|≤|≥)?\s*(-?\d+(?:\.\d+)?)")


def _normalize_operator(raw):
    if raw == "≤":
        return "<="
    if raw == "≥":
        return ">="
    return raw or None


def _parse_value(text):
    if text is None:
        return None
    match = LEADING_OPERATOR.match(str(text).strip())
    if not match:
        return None
    try:
        number = float(match.group(2))
    except ValueError:
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return {"number": number, "operator": _normalize_operator(match.group(1))}


def _parse_reference_range(range_text):
    if range_text is None:
        return None
    text = str(range_text).strip()
    if text.casefold() in MISSING_RANGE_LABELS:
        return None

    between = re.search(
        r"(-?\d+(?:\.\d+)?)\s*(?:-|–|—|to)\s*(-?\d+(?:\.\d+)?)",
        text,
        re.IGNORECASE,
    )
    if between:
        low = float(between.group(1))
        high = float(between.group(2))
        return {
            "min": low,
            "minInclusive": True,
            "max": high,
            "maxInclusive": True,
        }

    single = re.match(r"^\s*(<=|>=|<|>|≤|≥)\s*(-?\d+(?:\.\d+)?)", text)
    if single:
        bound = float(single.group(2))
        operator = _normalize_operator(single.group(1))
        if operator in ("<", "<="):
            return {
                "min": None,
                "minInclusive": True,
                "max": bound,
                "maxInclusive": operator == "<=",
            }
        return {
            "min": bound,
            "minInclusive": operator == ">=",
            "max": None,
            "maxInclusive": True,
        }

    return None


def _is_explicitly_normal(item) -> bool:
    value_text = str((item or {}).get("value") or "")
    if not REASSURING_WORDS.search(value_text):
        return False
    stripped = REASSURING_WORDS.sub(" ", value_text)
    return not (
        ABNORMAL_WORDS.search(stripped)
        or PRESENCE_GRADE.search(stripped)
        or ABNORMAL_MARKERS.search(stripped)
    )


def _has_explicit_abnormal_flag(item) -> bool:
    if _is_explicitly_normal(item):
        return False

    value_text = str((item or {}).get("value") or "")
    if ABNORMAL_MARKERS.search(value_text):
        return True
    if PRESENCE_GRADE.search(value_text):
        return True

    flag_text = " ".join(
        str(part)
        for part in (
            (item or {}).get("value"),
            (item or {}).get("unit"),
            (item or {}).get("reference_range"),
        )
        if part is not None and str(part).strip() != ""
    )
    return bool(ABNORMAL_WORDS.search(flag_text))


def _definitely_below(parsed, reference_range) -> bool:
    if reference_range["min"] is None:
        return False
    value = parsed["number"]
    operator = parsed["operator"]
    if operator in (">", ">="):
        return False
    if operator == "<":
        return value <= reference_range["min"]
    return value < reference_range["min"] or (
        value == reference_range["min"] and not reference_range["minInclusive"]
    )


def _definitely_above(parsed, reference_range) -> bool:
    if reference_range["max"] is None:
        return False
    value = parsed["number"]
    operator = parsed["operator"]
    if operator in ("<", "<="):
        return False
    if operator == ">":
        return value >= reference_range["max"]
    return value > reference_range["max"] or (
        value == reference_range["max"] and not reference_range["maxInclusive"]
    )


def _definitely_within(parsed, reference_range) -> bool:
    value = parsed["number"]
    operator = parsed["operator"]

    lower_ok = True
    if reference_range["min"] is not None:
        if operator in ("<", "<="):
            lower_ok = False
        elif operator == ">":
            lower_ok = value >= reference_range["min"]
        else:
            lower_ok = value > reference_range["min"] or (
                value == reference_range["min"] and reference_range["minInclusive"]
            )

    upper_ok = True
    if reference_range["max"] is not None:
        if operator in (">", ">="):
            upper_ok = False
        elif operator == "<":
            upper_ok = value <= reference_range["max"]
        else:
            upper_ok = value < reference_range["max"] or (
                value == reference_range["max"] and reference_range["maxInclusive"]
            )

    return lower_ok and upper_ok


def _evaluate_range(parsed, reference_range) -> str:
    if _definitely_below(parsed, reference_range):
        return "below"
    if _definitely_above(parsed, reference_range):
        return "above"
    if _definitely_within(parsed, reference_range):
        return "within"
    return "unknown"


def value_needs_attention(item) -> bool:
    if not item:
        return False
    if _has_explicit_abnormal_flag(item):
        return True

    reference_range = _parse_reference_range(item.get("reference_range"))
    parsed = _parse_value(item.get("value"))
    if reference_range is None or parsed is None:
        return False

    return _evaluate_range(parsed, reference_range) in ("above", "below")
