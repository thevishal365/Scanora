"""Evaluate the source pipeline offline with hand-authored PDF and image cases."""

import argparse
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

from evaluation.metrics import align_values
from evaluation.source_fixtures import make_document
from services.analysis_schema import parse_model_json
from services.document_text import acquire_text
from services.evidence_verification import _equal_range, _equal_value, verify_report
from services.measurement_parser import parse_numeric_value
from services.result_evaluator import _unit_key

DATASET = Path(__file__).with_name("dataset") / "source_evidence_v4.json"
ROW_FIELDS = ("name", "value", "unit", "reference_range", "page", "printed_flag", "extraction_status")


def ground_rows(case):
    return [{key: row[key] for key in ROW_FIELDS if key in row} for row in case["rows"]]


def synthetic_payload(rows):
    return {"overall_summary": "Synthetic source evidence", "reports": [{
        "source_id": "source-1", "report_name": "Synthetic fixture", "summary": "Synthetic source evidence",
        "key_findings": [], "simple_explanation": "Synthetic source evidence", "important_values": rows,
    }]}


def load_dataset():
    raw = DATASET.read_bytes()
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def _ratio(n, d):
    return {"numerator": n, "denominator": d, "rate": n / d if d else None}


def _semantics(expected, actual):
    a, b = parse_numeric_value(expected["value"]), parse_numeric_value(actual["value"])
    return {
        "raw_value": expected["value"] == actual["value"],
        "semantic_value": _equal_value(expected["value"], actual["value"]),
        "operator": (a.operator if a else None) == (b.operator if b else None),
        "unit": _unit_key(expected.get("unit")) == _unit_key(actual.get("unit")),
        "reference": _equal_range(expected.get("reference_range", ""), actual.get("reference_range", "")),
        "flag": expected.get("printed_flag") == actual.get("printed_flag"),
        "page": expected.get("page") == actual.get("page"),
        "test": expected["name"] == actual["name"],
        "extraction_status": expected.get("extraction_status", "clear") == actual["extraction_status"],
    }


def evaluate_case(case, report, *, offline=True):
    gold = ground_rows(case)
    predicted = report.get("important_values", [])
    pairs, _missing, _extra = align_values(gold, predicted)
    counts = Counter(gold=len(gold), predicted=len(predicted), aligned=len(pairs))
    states = Counter(row.get("verification", {}).get("status", "missing") for row in predicted)
    counts["verified"] = states["source_matched"]
    counts["conflicts"] = states["source_conflict"]
    counts["independent_evidence"] = sum(bool(row.get("verification", {}).get("evidence_text")) for row in predicted)
    counts["correct_source"] = len(pairs) if report.get("source_id") == "source-1" else 0
    counts["pages_claimed"] = sum(row.get("page") is not None for row in predicted)
    if offline:
        counts["expected_verified"] = sum(row["verification"] == "source_matched" for row in case["rows"])
        counts["expected_conflicts"] = sum(row["verification"] == "source_conflict" for row in case["rows"])
    for gold_index, predicted_index in pairs:
        expected = case["rows"][gold_index]
        actual = predicted[predicted_index]
        fields = _semantics(expected, actual)
        for name, correct in fields.items():
            counts[name + "_correct"] += correct
        comparable_fields = ("value", "unit", "reference_range", "printed_flag")
        unavailable = {"", "unclear", "not shown"}
        for field in comparable_fields:
            if str(expected.get(field) or "").lower() in unavailable:
                counts["unavailable_fields"] += 1
                counts["fabricated_fields"] += str(actual.get(field) or "").lower() not in unavailable
        complete = all(correct for name, correct in fields.items() if name != "raw_value")
        counts["complete"] += complete
        verified = actual.get("verification", {}).get("status") == "source_matched"
        counts["accurate_verified"] += verified and complete
        counts["correct_verified"] += verified and complete and (not offline or expected["verification"] == "source_matched")
        if offline:
            expected_state = expected["verification"]
            actual_state = actual.get("verification", {}).get("status")
            counts["correct_conflicts"] += actual_state == expected_state == "source_conflict"
            counts["correct_states"] += actual_state == expected_state
            counts["expected_abstentions"] += expected["comparison"] == "unable_to_evaluate"
            counts["correct_abstentions"] += actual["comparison_status"] == expected["comparison"] == "unable_to_evaluate"
            counts["correct_comparisons"] += actual["comparison_status"] == expected["comparison"]
            counts["wrong_within_range"] += actual["comparison_status"] == "within_range" and expected["comparison"] != "within_range"
            counts["wrong_outside_range"] += actual["comparison_status"] in {"above_range", "below_range"} and actual["comparison_status"] != expected["comparison"]
    return counts, states


def _summarize(counts, *, offline):
    paired, gold, predicted = (counts[key] for key in ("aligned", "gold", "predicted"))
    result = {
        "measurement_precision": _ratio(paired, predicted),
        "measurement_recall": _ratio(paired, gold),
        "measurement_f1": 2 * paired / (predicted + gold) if predicted + gold else None,
        "fabricated_measurements": _ratio(predicted - paired, predicted),
        "omitted_measurements": _ratio(gold - paired, gold),
        "fabricated_fields": _ratio(counts["fabricated_fields"], counts["unavailable_fields"]),
        "correct_source": _ratio(counts["correct_source"], paired),
        "source_page_availability": _ratio(counts["pages_claimed"], predicted),
        "evidence_coverage": _ratio(counts["independent_evidence"], predicted),
        "complete_measurement_match": _ratio(counts["complete"], paired),
        "verification_coverage": _ratio(counts["verified"], predicted),
        "verification_precision": _ratio(counts["correct_verified"], counts["verified"]),
        "accuracy_among_verified": _ratio(counts["accurate_verified"], counts["verified"]),
        "false_verification_rate": _ratio(counts["verified"] - counts["correct_verified"], counts["verified"]),
    }
    for name in ("raw_value", "semantic_value", "operator", "unit", "reference", "flag", "page", "test", "extraction_status"):
        result[name + "_match"] = _ratio(counts[name + "_correct"], paired)
    if offline:
        result.update(
            verification_recall=_ratio(counts["correct_verified"], counts["expected_verified"]),
            verification_state_accuracy=_ratio(counts["correct_states"], paired),
            conflict_precision=_ratio(counts["correct_conflicts"], counts["conflicts"]),
            conflict_recall=_ratio(counts["correct_conflicts"], counts["expected_conflicts"]),
            comparison_accuracy=_ratio(counts["correct_comparisons"], paired),
            appropriate_abstention=_ratio(counts["correct_abstentions"], counts["expected_abstentions"]),
            incorrect_within_range=_ratio(counts["wrong_within_range"], paired),
            incorrect_outside_range=_ratio(counts["wrong_outside_range"], paired),
        )
    return result


def summarize(dataset, dataset_hash, observations, *, offline=True):
    counts, states = Counter(), Counter()
    by_type, by_case = {}, {}
    for case, report in observations:
        case_counts, case_states = evaluate_case(case, report, offline=offline)
        counts.update(case_counts)
        states.update(case_states)
        by_type.setdefault(case["kind"], Counter()).update(case_counts)
        by_case[case["id"]] = {"counts": dict(case_counts), "verification_states": dict(case_states)}
    return {
        "mode": "offline_simulated_extraction" if offline else "live_synthetic_extraction",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "dataset": {"name": dataset["name"], "version": dataset["version"], "sha256": dataset_hash},
        "schema_version": "4.0", "configuration": {"ocr": False, "documents": len(observations)},
        "dependencies": {name: version(name) for name in ("pypdf", "Pillow", "google-genai")},
        "provider_requests": 0 if offline else None, "provider_usage": None, "cost": None,
        "counts": dict(counts), "verification_states": dict(states), "metrics": _summarize(counts, offline=offline),
        "document_types": {kind: _summarize(data, offline=offline) for kind, data in by_type.items()},
        "cases": by_case,
    }


def run_offline():
    dataset, digest = load_dataset()
    observations = []
    for case in dataset["cases"]:
        mock_rows = [{**raw, **row["prediction"]} for row, raw in zip(case["rows"], ground_rows(case))
                     if row["prediction"] is not None]
        mock_rows.extend(case.get("extra_predictions", []))
        parsed = parse_model_json(json.dumps(synthetic_payload(mock_rows)), ["source-1"])
        report = parsed["reports"][0]
        content, mime = make_document(case["kind"], case.get("pages", ()))
        verify_report(report, acquire_text(content, mime))
        observations.append((case, report))
    return summarize(dataset, digest, observations)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    report = json.dumps(run_offline(), indent=2)
    if args.json:
        args.json.write_text(report + "\n", encoding="utf-8")
    else:
        print(report)
