"""Source consistency checks for explicit row-shaped native PDF text."""

import re
import unicodedata
from dataclasses import dataclass
from typing import Literal, TypedDict

from services.document_text import DocumentText
from services.measurement_parser import parse_numeric_value, parse_reference_interval
from services.result_evaluator import _unit_key

VerificationStatus = Literal["source_matched", "partially_matched", "not_independently_verified", "verification_unavailable", "source_conflict"]
FieldStatus = Literal["matched", "conflict", "unverified"]
FIELD_NAMES = ("name", "value", "unit", "reference_range", "printed_flag", "source", "page")
REQUIRED_FOR_COMPARISON = {"name", "value", "unit", "reference_range", "source", "page"}
_MISSING = {"", "not shown", "not provided", "n/a", "unclear", "—"}
_SYMBOLS = str.maketrans({"−": "-", "–": "-", "—": "-", "µ": "u", "μ": "u"})
_CELL_GAP = re.compile(r"\t+| {2,}")
_QUALITATIVE = re.compile(r"(?:negative|positive|non[- ]?reactive|reactive|indeterminate|trace|detected|not detected|absent|present|[1-4]\+)", re.IGNORECASE)
_UNIT = re.compile(r"[A-Za-zµμ%°][A-Za-z0-9µμ%°/·^.* -]{0,27}")


class Verification(TypedDict):
    status: VerificationStatus
    fields: dict[str, FieldStatus]
    reason: str | None
    page: int | None
    evidence_text: str | None


@dataclass(frozen=True)
class SourceRow:
    page: int
    text: str
    cells: tuple[str, ...]


def _clean(text: str | None) -> str:
    return " ".join(unicodedata.normalize("NFC", text or "").split())


def _value(text: str | None) -> str:
    normalized = _clean(text)
    return "" if normalized.casefold() in _MISSING else normalized


def _equal_value(source: str, model: str) -> bool:
    if source == model:
        return True
    a, b = parse_numeric_value(source), parse_numeric_value(model)
    if not a or not b:
        return source.casefold() == model.casefold()
    return (a.operator, a.value, _unit_key(a.unit), a.trailing_flag) == (b.operator, b.value, _unit_key(b.unit), b.trailing_flag)


def _equal_range(source: str, model: str) -> bool:
    if source.translate(_SYMBOLS) == model.translate(_SYMBOLS):
        return True
    a, b = parse_reference_interval(source), parse_reference_interval(model)
    if not a or not b:
        return False
    return (a.lower, a.upper, a.lower_inclusive, a.upper_inclusive, _unit_key(a.unit)) == (
        b.lower, b.upper, b.lower_inclusive, b.upper_inclusive, _unit_key(b.unit)
    )


def index_rows(document: DocumentText) -> dict[str, list[SourceRow]]:
    rows: dict[str, list[SourceRow]] = {}
    for page in document.pages:
        for raw in page.text.splitlines():
            if len(raw) > 500:
                continue
            cells = tuple(part.strip() for part in (raw.split("|") if "|" in raw else _CELL_GAP.split(raw.strip())))
            if len(cells) not in {4, 5} or not cells[0] or not cells[1]:
                continue
            _, value, unit, reference = cells[:4]
            number = parse_numeric_value(value)
            if (not (number or _QUALITATIVE.fullmatch(value) or not _value(value))
                    or (number and (number.unit or number.trailing_flag))
                    or (_value(unit) and not _UNIT.fullmatch(unit))
                    or (_value(reference) and not parse_reference_interval(reference))):
                continue
            rows.setdefault(_clean(cells[0]).casefold(), []).append(SourceRow(page.page, raw, cells))
    return rows


def verify_measurement(measurement: dict, document: DocumentText, rows=None) -> Verification:
    fields: dict[str, FieldStatus] = dict.fromkeys(FIELD_NAMES, "unverified")
    claimed_page = measurement.get("page")
    if claimed_page is not None and document.page_count is not None and claimed_page > document.page_count:
        fields["page"] = "conflict"
        return {"status": "source_conflict", "reason": "page_out_of_bounds",
                "fields": fields, "page": None, "evidence_text": None}
    if not document.pages:
        return {"status": "verification_unavailable", "reason": document.reason,
                "fields": fields, "page": None, "evidence_text": None}
    indexed = index_rows(document) if rows is None else rows
    candidates = indexed.get(_clean(measurement.get("name")).casefold(), ())
    local = [candidate for candidate in candidates if candidate.page == claimed_page]
    candidate = local[0] if len(local) == 1 else (
        candidates[0] if not local and len(candidates) == 1 and (claimed_page is None or document.complete) else None
    )
    if candidate is None:
        return {"status": "not_independently_verified", "reason": "ambiguous_row" if candidates else "no_associated_row",
                "fields": fields, "page": None, "evidence_text": None}

    fields["source"] = fields["name"] = "matched"
    # Four columns supply no evidence about flags. An explicit fifth cell
    # can support a flag or an empty printed flag slot.
    comparators = {"value": _equal_value, "unit": lambda a, b: _unit_key(a) == _unit_key(b),
                   "reference_range": _equal_range, "printed_flag": lambda a, b: a.casefold() == b.casefold()}
    for (field, match), cell in zip(comparators.items(), candidate.cells[1:]):
        observed = _value(cell)
        expected = _value(measurement.get(field))
        if field == "value" and measurement.get("extraction_status") != "clear":
            continue
        if not expected and observed:
            continue
        fields[field] = "matched" if match(observed, expected) else "conflict"

    if claimed_page == candidate.page:
        fields["page"] = "matched"
    elif claimed_page is not None:
        # A mismatching page is a contradiction only when the complete row
        # itself is corroborated elsewhere in a fully inspected document.
        if all(fields[field] == "matched" for field in ("value", "unit", "reference_range")):
            fields["page"] = "conflict"
        else:
            return {"status": "not_independently_verified", "reason": "page_unconfirmed",
                    "fields": dict.fromkeys(FIELD_NAMES, "unverified"), "page": None, "evidence_text": None}

    needed = REQUIRED_FOR_COMPARISON | ({"printed_flag"} if _value(measurement.get("printed_flag")) else set())
    status: VerificationStatus = "partially_matched"
    reason = "insufficient_fields"
    if "conflict" in fields.values():
        status, reason = "source_conflict", "field_mismatch"
    elif all(fields[field] == "matched" for field in needed):
        status, reason = "source_matched", None
    return {"status": status, "reason": reason, "fields": fields, "page": candidate.page,
            "evidence_text": candidate.text}


def verify_report(report: dict, document: DocumentText) -> None:
    rows = index_rows(document)
    report["source_text_status"] = document.reason or "native_text"
    for measurement in report["important_values"]:
        verification = verify_measurement(measurement, document, rows)
        measurement["verification"] = verification
        if any(verification["fields"][field] == "conflict" for field in REQUIRED_FOR_COMPARISON):
            measurement.update(comparison_status="unable_to_evaluate", comparison_reason="source_conflict",
                               range_position=None, flag_conflict=False, evaluation_status="unable_to_evaluate")
