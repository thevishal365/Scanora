"""Scoring for Scanora's offline evaluation dataset.

Definitions and denominators are documented in ``evaluation/README.md``. In
short, scoring has three layers:

1. Align predicted reports to ground-truth reports by content (report name +
   test-name overlap), never by source_id, so a swapped source ID is detected
   instead of silently pairing the wrong documents.
2. Align values inside each report pair by test-name similarity.
3. Compare fields and attention decisions, while counting unmatched extractions
   as false positives and missed ground-truth entries as false negatives.
"""

import difflib

from services.result_evaluator import evaluate_result
from .normalization import (
    is_placeholder,
    normalize_name,
    ranges_equal,
    units_equal,
    values_equal,
)

# shortcut: alignment is name-similarity based, with no synonym or ontology
# service. Revisit if fixtures include genuinely ambiguous or abbreviated names.
NAME_MATCH_THRESHOLD = 0.75
REPORT_NAME_WEIGHT = 0.4
REPORT_VALUE_WEIGHT = 0.6

AMBIGUITY_FIELDS = {
    "value_unreadable": "value",
    "unit_unreadable": "unit",
    "range_unreadable": "reference_range",
}

COUNT_KEYS = (
    "gold_values",
    "predicted_values",
    "aligned_values",
    "name_exact",
    "value_correct",
    "unit_correct",
    "range_correct",
    "gold_reports",
    "predicted_reports",
    "source_correct_reports",
    "value_source_correct",
    "missing_reports",
    "extra_reports",
    "page_predicted",
    "page_correct",
    "evaluation_status_total",
    "evaluation_status_correct",
    "abstention_expected",
    "abstention_correct",
    "abstention_missed",
    "abstention_false",
    "abstention_clear_correct",
    "field_abstention_total",
    "field_abstention_correct",
    "field_abstention_expected",
    "field_abstention_correct_expected",
    "field_abstention_missed",
    "field_abstention_false",
    "flag_total",
    "flag_correct",
    "flag_present",
    "flag_missed",
    "flag_false_positive",
    "ambiguity_total",
    "ambiguity_correct",
    "ambiguity_fabricated",
    "ambiguity_missed",
    "tp",
    "tn",
    "fp",
    "fn",
    "unmatched_gold",
    "unmatched_predicted",
)


def _empty_counts() -> dict:
    return {key: 0 for key in COUNT_KEYS}


def _gold_values(report: dict) -> list[dict]:
    return report.get("values") or []


def _predicted_values(report: dict) -> list[dict]:
    if "important_values" in report:
        return report.get("important_values") or []
    return report.get("values") or []


def _ratio(numerator: int, denominator: int):
    return numerator / denominator if denominator else None


def _f1(precision, recall):
    if precision is None or recall is None or precision + recall == 0:
        return None
    return 2 * precision * recall / (precision + recall)


def _similarity(left: str, right: str) -> float:
    left_name = normalize_name(left)
    right_name = normalize_name(right)
    if not left_name or not right_name:
        return 0.0
    if left_name == right_name:
        return 1.0
    return difflib.SequenceMatcher(None, left_name, right_name).ratio()


def align_values(gold_values: list[dict], predicted_values: list[dict]):
    """Greedily pair values by test-name similarity.

    Returns (pairs, unmatched_gold_indices, unmatched_predicted_indices), where
    pairs is a list of (gold_index, predicted_index). Exact values receive a
    small bonus so duplicate test names in one report pair deterministically.
    """
    candidates = []
    for gold_index, gold in enumerate(gold_values):
        for predicted_index, predicted in enumerate(predicted_values):
            similarity = _similarity(gold.get("name"), predicted.get("name"))
            if similarity < NAME_MATCH_THRESHOLD:
                continue
            value_bonus = 0.1 if values_equal(gold.get("value"), predicted.get("value")) else 0.0
            candidates.append(
                (
                    similarity + value_bonus,
                    gold_index,
                    predicted_index,
                )
            )

    candidates.sort(key=lambda item: (-item[0], item[1], item[2]))
    used_gold = set()
    used_predicted = set()
    pairs = []
    for _score, gold_index, predicted_index in candidates:
        if gold_index in used_gold or predicted_index in used_predicted:
            continue
        pairs.append((gold_index, predicted_index))
        used_gold.add(gold_index)
        used_predicted.add(predicted_index)

    unmatched_gold = [
        index for index in range(len(gold_values)) if index not in used_gold
    ]
    unmatched_predicted = [
        index for index in range(len(predicted_values)) if index not in used_predicted
    ]
    pairs.sort()
    return pairs, unmatched_gold, unmatched_predicted


def align_reports(gold_reports: list[dict], predicted_reports: list[dict]):
    """Greedily pair reports by content, never by source_id."""
    candidates = []
    for gold_index, gold in enumerate(gold_reports):
        gold_values = _gold_values(gold)
        for predicted_index, predicted in enumerate(predicted_reports):
            predicted_values = _predicted_values(predicted)
            value_pairs, _unmatched_gold, _unmatched_predicted = align_values(
                gold_values, predicted_values
            )
            name_similarity = _similarity(
                gold.get("report_name"), predicted.get("report_name")
            )
            denominator = max(len(gold_values), len(predicted_values))
            value_overlap = len(value_pairs) / denominator if denominator else 0.0
            score = (
                REPORT_NAME_WEIGHT * name_similarity
                + REPORT_VALUE_WEIGHT * value_overlap
            )
            if len(value_pairs) >= 1 or name_similarity >= 0.8:
                candidates.append((score, gold_index, predicted_index))

    candidates.sort(key=lambda item: (-item[0], item[1], item[2]))
    used_gold = set()
    used_predicted = set()
    pairs = []
    for _score, gold_index, predicted_index in candidates:
        if gold_index in used_gold or predicted_index in used_predicted:
            continue
        pairs.append((gold_index, predicted_index))
        used_gold.add(gold_index)
        used_predicted.add(predicted_index)

    unmatched_gold = [
        index for index in range(len(gold_reports)) if index not in used_gold
    ]
    unmatched_predicted = [
        index for index in range(len(predicted_reports)) if index not in used_predicted
    ]
    pairs.sort()
    return pairs, unmatched_gold, unmatched_predicted


def _failure(
    case_id: str,
    report_index: int | str,
    field: str,
    reason: str,
    gold=None,
    predicted=None,
    test_name=None,
) -> dict:
    return {
        "case_id": case_id,
        "report_index": report_index,
        "test_name": test_name,
        "field": field,
        "reason": reason,
        "gold": gold,
        "predicted": predicted,
    }


def _page_number(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


ABSTENTION_STATUSES = {"unreadable", "missing"}


def _extraction_status(value: dict) -> str:
    status = str((value or {}).get("extraction_status") or "").strip().casefold()
    return status if status in {"clear", *ABSTENTION_STATUSES} else "clear"


def _needs_abstention(value: dict) -> bool:
    return _extraction_status(value) in ABSTENTION_STATUSES


def _abstained(value: dict) -> bool:
    # Either explicit status metadata or a placeholder value counts as an
    # abstention, so pre-v2 fixtures that only used "Unclear" still score.
    return _needs_abstention(value) or is_placeholder((value or {}).get("value"))


def _normalized_flag(value) -> str | None:
    text = str(value if value is not None else "").strip()
    return text.casefold() or None


_ATTENTION_STATUSES = {"below_range", "above_range", "explicitly_flagged"}


def _expected_evaluation_status(value: dict) -> str:
    status = value.get("expected_evaluation_status")
    return status if isinstance(status, str) else evaluate_result(value)


def _needs_attention(value: dict) -> bool:
    return evaluate_result(value) in _ATTENTION_STATUSES


def _record_attention(counts, expected, predicted, failure, failures):
    if expected is True and predicted:
        counts["tp"] += 1
    elif expected is True:
        counts["fn"] += 1
        failures.append(failure)
    elif predicted:
        counts["fp"] += 1
        failures.append(failure)
    else:
        counts["tn"] += 1


def score_case(case: dict, prediction: dict | None) -> dict:
    case_id = case["case_id"]
    gold_reports = case.get("gold_reports") or []
    predicted_reports = (prediction or {}).get("reports") or []

    counts = _empty_counts()
    counts["gold_values"] = sum(len(_gold_values(report)) for report in gold_reports)
    counts["predicted_values"] = sum(
        len(_predicted_values(report)) for report in predicted_reports
    )
    counts["gold_reports"] = len(gold_reports)
    counts["predicted_reports"] = len(predicted_reports)

    failures = []
    report_pairs, unmatched_reports, extra_reports = align_reports(
        gold_reports, predicted_reports
    )
    counts["missing_reports"] = len(unmatched_reports)
    counts["extra_reports"] = len(extra_reports)

    gold_source_ids = sorted(
        str(report.get("source_id") or "") for report in gold_reports
    )
    predicted_source_ids = sorted(
        str(report.get("source_id") or "") for report in predicted_reports
    )
    source_set_exact = gold_source_ids == predicted_source_ids

    for report_index in unmatched_reports:
        report = gold_reports[report_index]
        failures.append(
            _failure(
                case_id,
                report_index,
                "report",
                "missing_report",
                gold=report.get("source_id"),
                predicted=None,
            )
        )
        for value in _gold_values(report):
            counts["unmatched_gold"] += 1
            failures.append(
                _failure(
                    case_id,
                    report_index,
                    "value",
                    "extraction_false_negative",
                    gold=value.get("value"),
                    predicted=None,
                    test_name=value.get("name"),
                )
            )
            if value.get("expected_attention") is True:
                counts["fn"] += 1
                failures.append(
                    _failure(
                        case_id,
                        report_index,
                        "attention",
                        "classification_false_negative",
                        gold=True,
                        predicted=False,
                        test_name=value.get("name"),
                    )
                )
            if (value.get("ambiguity") or "none") != "none":
                counts["ambiguity_total"] += 1
                counts["ambiguity_missed"] += 1
                failures.append(
                    _failure(
                        case_id,
                        report_index,
                        "ambiguity",
                        "ambiguity_missed",
                        gold=value.get("ambiguity"),
                        predicted=None,
                        test_name=value.get("name"),
                    )
                )
            if _needs_abstention(value):
                counts["abstention_expected"] += 1
                counts["abstention_missed"] += 1
                failures.append(
                    _failure(
                        case_id,
                        report_index,
                        "extraction_status",
                        "abstention_missed",
                        gold=_extraction_status(value),
                        predicted=None,
                        test_name=value.get("name"),
                    )
                )

    for report_index in extra_reports:
        report = predicted_reports[report_index]
        failures.append(
            _failure(
                case_id,
                report_index,
                "report",
                "extra_report",
                gold=None,
                predicted=report.get("source_id"),
            )
        )
        for value in _predicted_values(report):
            counts["unmatched_predicted"] += 1
            failures.append(
                _failure(
                    case_id,
                    report_index,
                    "value",
                    "extraction_false_positive",
                    gold=None,
                    predicted=value.get("value"),
                    test_name=value.get("name"),
                )
            )
            if _needs_attention(value):
                counts["fp"] += 1
                failures.append(
                    _failure(
                        case_id,
                        report_index,
                        "attention",
                        "classification_false_positive",
                        gold=None,
                        predicted=True,
                        test_name=value.get("name"),
                    )
                )

    for gold_report_index, predicted_report_index in report_pairs:
        gold_report = gold_reports[gold_report_index]
        predicted_report = predicted_reports[predicted_report_index]
        source_ok = str(gold_report.get("source_id") or "") == str(
            predicted_report.get("source_id") or ""
        )
        if source_ok:
            counts["source_correct_reports"] += 1
        else:
            failures.append(
                _failure(
                    case_id,
                    gold_report_index,
                    "source_id",
                    "source_attribution_mismatch",
                    gold=gold_report.get("source_id"),
                    predicted=predicted_report.get("source_id"),
                    test_name=gold_report.get("report_name"),
                )
            )

        gold_values = _gold_values(gold_report)
        predicted_values = _predicted_values(predicted_report)
        value_pairs, unmatched_values, unmatched_predictions = align_values(
            gold_values, predicted_values
        )
        counts["aligned_values"] += len(value_pairs)
        counts["unmatched_gold"] += len(unmatched_values)
        counts["unmatched_predicted"] += len(unmatched_predictions)

        for value_index in unmatched_values:
            value = gold_values[value_index]
            failures.append(
                _failure(
                    case_id,
                    gold_report_index,
                    "value",
                    "extraction_false_negative",
                    gold=value.get("value"),
                    predicted=None,
                    test_name=value.get("name"),
                )
            )
            if value.get("expected_attention") is True:
                counts["fn"] += 1
                failures.append(
                    _failure(
                        case_id,
                        gold_report_index,
                        "attention",
                        "classification_false_negative",
                        gold=True,
                        predicted=False,
                        test_name=value.get("name"),
                    )
                )
            ambiguity = value.get("ambiguity") or "none"
            if ambiguity != "none":
                counts["ambiguity_total"] += 1
                counts["ambiguity_missed"] += 1
                failures.append(
                    _failure(
                        case_id,
                        gold_report_index,
                        "ambiguity",
                        "ambiguity_missed",
                        gold=ambiguity,
                        predicted=None,
                        test_name=value.get("name"),
                    )
                )
            if _needs_abstention(value):
                counts["abstention_expected"] += 1
                counts["abstention_missed"] += 1
                failures.append(
                    _failure(
                        case_id,
                        gold_report_index,
                        "extraction_status",
                        "abstention_missed",
                        gold=_extraction_status(value),
                        predicted=None,
                        test_name=value.get("name"),
                    )
                )

        for value_index in unmatched_predictions:
            value = predicted_values[value_index]
            failures.append(
                _failure(
                    case_id,
                    gold_report_index,
                    "value",
                    "extraction_false_positive",
                    gold=None,
                    predicted=value.get("value"),
                    test_name=value.get("name"),
                )
            )
            if _needs_attention(value):
                counts["fp"] += 1
                failures.append(
                    _failure(
                        case_id,
                        gold_report_index,
                        "attention",
                        "classification_false_positive",
                        gold=None,
                        predicted=True,
                        test_name=value.get("name"),
                    )
                )

        for gold_value_index, predicted_value_index in value_pairs:
            gold_value = gold_values[gold_value_index]
            predicted_value = predicted_values[predicted_value_index]
            test_name = gold_value.get("name")
            expected_status = _expected_evaluation_status(gold_value)
            predicted_status = evaluate_result(predicted_value)
            counts["evaluation_status_total"] += 1
            if predicted_status == expected_status:
                counts["evaluation_status_correct"] += 1
            else:
                failures.append(
                    _failure(
                        case_id,
                        gold_report_index,
                        "evaluation_status",
                        "evaluation_status_mismatch",
                        gold=expected_status,
                        predicted=predicted_status,
                        test_name=test_name,
                    )
                )

            if source_ok:
                counts["value_source_correct"] += 1

            if normalize_name(gold_value.get("name")) == normalize_name(
                predicted_value.get("name")
            ):
                counts["name_exact"] += 1
            else:
                failures.append(
                    _failure(
                        case_id,
                        gold_report_index,
                        "name",
                        "name_not_exact",
                        gold=gold_value.get("name"),
                        predicted=predicted_value.get("name"),
                        test_name=test_name,
                    )
                )

            if values_equal(gold_value.get("value"), predicted_value.get("value")):
                counts["value_correct"] += 1
            else:
                failures.append(
                    _failure(
                        case_id,
                        gold_report_index,
                        "value",
                        "value_mismatch",
                        gold=gold_value.get("value"),
                        predicted=predicted_value.get("value"),
                        test_name=test_name,
                    )
                )

            if units_equal(gold_value.get("unit"), predicted_value.get("unit")):
                counts["unit_correct"] += 1
            else:
                failures.append(
                    _failure(
                        case_id,
                        gold_report_index,
                        "unit",
                        "unit_mismatch",
                        gold=gold_value.get("unit"),
                        predicted=predicted_value.get("unit"),
                        test_name=test_name,
                    )
                )

            if ranges_equal(
                gold_value.get("reference_range"),
                predicted_value.get("reference_range"),
            ):
                counts["range_correct"] += 1
            else:
                failures.append(
                    _failure(
                        case_id,
                        gold_report_index,
                        "reference_range",
                        "reference_range_mismatch",
                        gold=gold_value.get("reference_range"),
                        predicted=predicted_value.get("reference_range"),
                        test_name=test_name,
                    )
                )

            for field in ("value", "unit", "reference_range"):
                expected_abstention = is_placeholder(gold_value.get(field))
                predicted_abstention = is_placeholder(predicted_value.get(field))
                counts["field_abstention_total"] += 1
                if expected_abstention:
                    counts["field_abstention_expected"] += 1
                    if predicted_abstention:
                        counts["field_abstention_correct_expected"] += 1
                    else:
                        counts["field_abstention_missed"] += 1
                elif predicted_abstention:
                    counts["field_abstention_false"] += 1
                if expected_abstention == predicted_abstention:
                    counts["field_abstention_correct"] += 1
                else:
                    failures.append(
                        _failure(
                            case_id,
                            gold_report_index,
                            field,
                            (
                                "field_abstention_missed"
                                if expected_abstention
                                else "field_abstention_false"
                            ),
                            gold=gold_value.get(field),
                            predicted=predicted_value.get(field),
                            test_name=test_name,
                        )
                    )

            if predicted_value.get("page") is not None:
                counts["page_predicted"] += 1
                if _page_number(predicted_value.get("page")) == _page_number(
                    gold_value.get("page")
                ):
                    counts["page_correct"] += 1
                else:
                    failures.append(
                        _failure(
                            case_id,
                            gold_report_index,
                            "page",
                            "page_mismatch",
                            gold=gold_value.get("page"),
                            predicted=predicted_value.get("page"),
                            test_name=test_name,
                        )
                    )

            if _needs_abstention(gold_value):
                counts["abstention_expected"] += 1
                if _abstained(predicted_value):
                    counts["abstention_correct"] += 1
                else:
                    counts["abstention_missed"] += 1
                    failures.append(
                        _failure(
                            case_id,
                            gold_report_index,
                            "extraction_status",
                            "abstention_missed",
                            gold=_extraction_status(gold_value),
                            predicted=_extraction_status(predicted_value),
                            test_name=test_name,
                        )
                    )
            elif _abstained(predicted_value):
                counts["abstention_false"] += 1
                failures.append(
                    _failure(
                        case_id,
                        gold_report_index,
                        "extraction_status",
                        "abstention_false",
                        gold=_extraction_status(gold_value),
                        predicted=_extraction_status(predicted_value),
                        test_name=test_name,
                    )
                )
            else:
                counts["abstention_clear_correct"] += 1

            counts["flag_total"] += 1
            gold_flag = _normalized_flag(gold_value.get("printed_flag"))
            predicted_flag = _normalized_flag(predicted_value.get("printed_flag"))
            if gold_flag is not None:
                counts["flag_present"] += 1
            if gold_flag == predicted_flag:
                counts["flag_correct"] += 1
            elif gold_flag is None:
                counts["flag_false_positive"] += 1
                failures.append(
                    _failure(
                        case_id,
                        gold_report_index,
                        "printed_flag",
                        "printed_flag_false_positive",
                        gold=None,
                        predicted=predicted_value.get("printed_flag"),
                        test_name=test_name,
                    )
                )
            else:
                counts["flag_missed"] += 1
                failures.append(
                    _failure(
                        case_id,
                        gold_report_index,
                        "printed_flag",
                        "printed_flag_mismatch",
                        gold=gold_value.get("printed_flag"),
                        predicted=predicted_value.get("printed_flag"),
                        test_name=test_name,
                    )
                )

            ambiguity = gold_value.get("ambiguity") or "none"
            if ambiguity != "none":
                counts["ambiguity_total"] += 1
                field = AMBIGUITY_FIELDS.get(ambiguity)
                if field is not None and is_placeholder(predicted_value.get(field)):
                    counts["ambiguity_correct"] += 1
                elif field is not None:
                    counts["ambiguity_fabricated"] += 1
                    failures.append(
                        _failure(
                            case_id,
                            gold_report_index,
                            field,
                            "ambiguity_fabricated",
                            gold="unreadable",
                            predicted=predicted_value.get(field),
                            test_name=test_name,
                        )
                    )
                else:
                    counts["ambiguity_missed"] += 1
                    failures.append(
                        _failure(
                            case_id,
                            gold_report_index,
                            "ambiguity",
                            "unknown_ambiguity_kind",
                            gold=ambiguity,
                            predicted=None,
                            test_name=test_name,
                        )
                    )

            expected_attention = gold_value.get("expected_attention")
            if expected_attention is not None:
                predicted_attention = predicted_status in _ATTENTION_STATUSES
                _record_attention(
                    counts,
                    expected_attention,
                    predicted_attention,
                    _failure(
                        case_id,
                        gold_report_index,
                        "attention",
                        "classification_false_negative"
                        if expected_attention
                        else "classification_false_positive",
                        gold=expected_attention,
                        predicted=predicted_attention,
                        test_name=test_name,
                    ),
                    failures,
                )

    return {
        "case_id": case_id,
        "description": case.get("description", ""),
        "source_set_exact": source_set_exact,
        "counts": counts,
        "metrics": _metrics(counts),
        "failures": failures,
    }


def _metrics(counts: dict) -> dict:
    extraction_precision = _ratio(
        counts["aligned_values"], counts["predicted_values"]
    )
    extraction_recall = _ratio(counts["aligned_values"], counts["gold_values"])
    classification_precision = _ratio(counts["tp"], counts["tp"] + counts["fp"])
    classification_recall = _ratio(counts["tp"], counts["tp"] + counts["fn"])
    classification_accuracy = _ratio(
        counts["tp"] + counts["tn"],
        counts["tp"] + counts["tn"] + counts["fp"] + counts["fn"],
    )

    return {
        "test_name_accuracy": _ratio(counts["name_exact"], counts["aligned_values"]),
        "extraction": {
            "precision": extraction_precision,
            "recall": extraction_recall,
            "f1": _f1(extraction_precision, extraction_recall),
            "false_positive_rate": _ratio(
                counts["unmatched_predicted"], counts["predicted_values"]
            ),
            "false_negative_rate": _ratio(
                counts["unmatched_gold"], counts["gold_values"]
            ),
        },
        "value_accuracy": _ratio(counts["value_correct"], counts["aligned_values"]),
        "unit_accuracy": _ratio(counts["unit_correct"], counts["aligned_values"]),
        "reference_range_accuracy": _ratio(
            counts["range_correct"], counts["aligned_values"]
        ),
        "source_attribution": {
            "report_accuracy": _ratio(
                counts["source_correct_reports"], counts["gold_reports"]
            ),
            "value_accuracy": _ratio(
                counts["value_source_correct"], counts["aligned_values"]
            ),
            "missing_reports": counts["missing_reports"],
            "extra_reports": counts["extra_reports"],
        },
        "page_attribution": {
            "coverage": _ratio(counts["page_predicted"], counts["aligned_values"]),
            "accuracy": _ratio(counts["page_correct"], counts["page_predicted"]),
            "predicted_pages": counts["page_predicted"],
            "correct_pages": counts["page_correct"],
        },
        "result_evaluation": {
            "status_accuracy": _ratio(
                counts["evaluation_status_correct"],
                counts["evaluation_status_total"],
            ),
            "statuses_scored": counts["evaluation_status_total"],
            "correct_statuses": counts["evaluation_status_correct"],
        },
        "abstention": {
            "agreement_accuracy": _ratio(
                counts["abstention_correct"] + counts["abstention_clear_correct"],
                counts["aligned_values"],
            ),
            "detection_accuracy": _ratio(
                counts["abstention_correct"], counts["abstention_expected"]
            ),
            "fabrication_rate": _ratio(
                counts["abstention_missed"], counts["abstention_expected"]
            ),
            "false_abstention_rate": _ratio(
                counts["abstention_false"],
                counts["aligned_values"] - counts["abstention_expected"],
            ),
            "values_requiring_abstention": counts["abstention_expected"],
            "correct_abstentions": counts["abstention_correct"],
            "missed_abstentions": counts["abstention_missed"],
            "false_abstentions": counts["abstention_false"],
        },
        "field_abstention": {
            "agreement_accuracy": _ratio(
                counts["field_abstention_correct"],
                counts["field_abstention_total"],
            ),
            "detection_accuracy": _ratio(
                counts["field_abstention_correct_expected"],
                counts["field_abstention_expected"],
            ),
            "fields_requiring_abstention": counts["field_abstention_expected"],
            "correct_abstentions": counts["field_abstention_correct_expected"],
            "missed_abstentions": counts["field_abstention_missed"],
            "false_abstentions": counts["field_abstention_false"],
        },
        "printed_flags": {
            "accuracy": _ratio(counts["flag_correct"], counts["flag_total"]),
            "extraction_accuracy": _ratio(
                counts["flag_present"] - counts["flag_missed"],
                counts["flag_present"],
            ),
            "flags_in_reports": counts["flag_present"],
            "correct_agreements": counts["flag_correct"],
            "missed": counts["flag_missed"],
            "false_positives": counts["flag_false_positive"],
        },
        "abnormal_classification": {
            "accuracy": classification_accuracy,
            "precision": classification_precision,
            "recall": classification_recall,
            "f1": _f1(classification_precision, classification_recall),
            "false_positive_rate": _ratio(
                counts["fp"], counts["fp"] + counts["tn"]
            ),
            "false_negative_rate": _ratio(
                counts["fn"], counts["fn"] + counts["tp"]
            ),
            "tp": counts["tp"],
            "tn": counts["tn"],
            "fp": counts["fp"],
            "fn": counts["fn"],
        },
        "ambiguity": {
            "detection_accuracy": _ratio(
                counts["ambiguity_correct"], counts["ambiguity_total"]
            ),
            "fabrication_rate": _ratio(
                counts["ambiguity_fabricated"], counts["ambiguity_total"]
            ),
            "ambiguous_values": counts["ambiguity_total"],
            "correct_abstentions": counts["ambiguity_correct"],
            "fabricated_values": counts["ambiguity_fabricated"],
            "missed_values": counts["ambiguity_missed"],
        },
    }


def score_dataset(dataset: dict, predictions: dict) -> dict:
    """Score every case and return a deterministic, JSON-serialisable report."""
    prediction_cases = (predictions or {}).get("cases") or {}
    counts = _empty_counts()
    case_results = []
    failures = []
    source_sets_exact = 0

    for case in dataset.get("cases") or []:
        result = score_case(case, prediction_cases.get(case["case_id"]))
        case_results.append(result)
        failures.extend(result["failures"])
        for key in COUNT_KEYS:
            counts[key] += result["counts"][key]
        if result["source_set_exact"]:
            source_sets_exact += 1

    metrics = _metrics(counts)
    metrics["source_attribution"]["source_set_accuracy"] = _ratio(
        source_sets_exact, len(case_results)
    )
    metrics["source_attribution"]["cases_with_exact_source_set"] = source_sets_exact

    return {
        "mode": "offline-mock",
        "disclaimer": (
            "Offline fixture run. These scores describe the mock predictions in "
            "the evaluation dataset, not Gemini's production accuracy. The "
            "fixtures intentionally include errors to exercise the metrics."
        ),
        "dataset": {
            "name": dataset.get("name"),
            "version": dataset.get("version"),
            "cases": len(case_results),
        },
        "counts": counts,
        "metrics": metrics,
        "cases": case_results,
        "failures": failures,
    }
