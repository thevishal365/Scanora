"""Offline evaluation runner for Scanora.

Run from the ``backend`` directory::

    python -m evaluation.runner
    python -m evaluation.runner --json evaluation/results/latest.json

The runner reads the synthetic dataset and a JSON file of mocked model outputs.
It makes no network calls and never imports the Gemini client, so an API key is
neither needed nor read. Live-model evaluation is intentionally out of scope for
this milestone: it requires explicit authorization and synthetic input files.
"""

import argparse
import json
from pathlib import Path

from .metrics import score_dataset

EVALUATION_DIR = Path(__file__).resolve().parent
DEFAULT_DATASET = EVALUATION_DIR / "dataset" / "synthetic_reports.json"
DEFAULT_PREDICTIONS = EVALUATION_DIR / "dataset" / "mock_predictions.json"


def _load_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def run(
    dataset_path: Path | str = DEFAULT_DATASET,
    predictions_path: Path | str = DEFAULT_PREDICTIONS,
) -> dict:
    dataset = _load_json(Path(dataset_path))
    predictions = _load_json(Path(predictions_path))

    if predictions.get("dataset") != dataset.get("name"):
        raise ValueError(
            "Prediction file dataset does not match the evaluation dataset: "
            f"{predictions.get('dataset')!r} != {dataset.get('name')!r}"
        )
    if predictions.get("dataset_version") != dataset.get("version"):
        raise ValueError(
            "Prediction file version does not match the evaluation dataset: "
            f"{predictions.get('dataset_version')!r} != {dataset.get('version')!r}"
        )

    return score_dataset(dataset, predictions)


def _percent(value) -> str:
    return "n/a" if value is None else f"{value * 100:.1f}%"


def _count(metric) -> str:
    return "n/a" if metric is None else f"{metric:.3f}"


def format_summary(result: dict) -> str:
    metrics = result["metrics"]
    counts = result["counts"]
    extraction = metrics["extraction"]
    source = metrics["source_attribution"]
    page = metrics["page_attribution"]
    result_evaluation = metrics["result_evaluation"]
    attention = metrics["abnormal_classification"]
    ambiguity = metrics["ambiguity"]
    abstention = metrics["abstention"]
    field_abstention = metrics["field_abstention"]
    flags = metrics["printed_flags"]

    lines = [
        "Scanora evaluation - OFFLINE MOCK RUN",
        (
            f"Dataset: {result['dataset']['name']} "
            f"v{result['dataset']['version']} | cases: {result['dataset']['cases']}"
        ),
        result["disclaimer"],
        (
            f"Values: {counts['gold_values']} gold, "
            f"{counts['predicted_values']} predicted, "
            f"{counts['aligned_values']} aligned"
        ),
        "",
        "Extraction",
        (
            "  Test-name accuracy: "
            f"{_percent(metrics['test_name_accuracy'])} "
            f"({counts['name_exact']}/{counts['aligned_values']})"
        ),
        (
            "  Extraction precision / recall / F1: "
            f"{_percent(extraction['precision'])} / "
            f"{_percent(extraction['recall'])} / "
            f"{_percent(extraction['f1'])}"
        ),
        (
            "  Extraction false positives / false negatives: "
            f"{_percent(extraction['false_positive_rate'])} / "
            f"{_percent(extraction['false_negative_rate'])}"
        ),
        (
            "  Value / unit / reference-range accuracy: "
            f"{_percent(metrics['value_accuracy'])} / "
            f"{_percent(metrics['unit_accuracy'])} / "
            f"{_percent(metrics['reference_range_accuracy'])}"
        ),
        "",
        "Attribution",
        (
            "  Source report / value accuracy: "
            f"{_percent(source['report_accuracy'])} / "
            f"{_percent(source['value_accuracy'])}"
        ),
        (
            "  Source-set accuracy (same IDs, any order): "
            f"{_percent(source['source_set_accuracy'])} "
            f"({source['cases_with_exact_source_set']}/"
            f"{result['dataset']['cases']} cases)"
        ),
        (
            "  Page coverage / accuracy: "
            f"{_percent(page['coverage'])} / {_percent(page['accuracy'])} "
            f"({page['correct_pages']}/{page['predicted_pages']})"
        ),
        (
            "  Deterministic result-status accuracy: "
            f"{_percent(result_evaluation['status_accuracy'])} "
            f"({result_evaluation['correct_statuses']}/"
            f"{result_evaluation['statuses_scored']})"
        ),
        "",
        "Abnormal-result classification",
        (
            "  Accuracy / precision / recall / F1: "
            f"{_percent(attention['accuracy'])} / "
            f"{_percent(attention['precision'])} / "
            f"{_percent(attention['recall'])} / "
            f"{_percent(attention['f1'])}"
        ),
        (
            "  False-positive / false-negative rate: "
            f"{_percent(attention['false_positive_rate'])} / "
            f"{_percent(attention['false_negative_rate'])} "
            f"(TP {attention['tp']}, TN {attention['tn']}, "
            f"FP {attention['fp']}, FN {attention['fn']})"
        ),
        "",
        "Ambiguity and unreadable information",
        (
            "  Detection accuracy / fabrication rate: "
            f"{_percent(ambiguity['detection_accuracy'])} / "
            f"{_percent(ambiguity['fabrication_rate'])} "
            f"({ambiguity['correct_abstentions']}/"
            f"{ambiguity['ambiguous_values']} correct abstentions)"
        ),
        "",
        "Field-level abstention, status and printed flags",
        (
            "  Abstention agreement / detection: "
            f"{_percent(abstention['agreement_accuracy'])} / "
            f"{_percent(abstention['detection_accuracy'])} "
            f"({abstention['correct_abstentions']}/"
            f"{abstention['values_requiring_abstention']} required abstentions)"
        ),
        (
            "  False abstentions / missed abstentions: "
            f"{abstention['false_abstentions']} / "
            f"{abstention['missed_abstentions']}"
        ),
        (
            "  Field abstention agreement / detection: "
            f"{_percent(field_abstention['agreement_accuracy'])} / "
            f"{_percent(field_abstention['detection_accuracy'])} "
            f"({field_abstention['correct_abstentions']}/"
            f"{field_abstention['fields_requiring_abstention']} required abstentions)"
        ),
        (
            "  Printed-flag accuracy / accuracy when a flag is printed: "
            f"{_percent(flags['accuracy'])} / "
            f"{_percent(flags['extraction_accuracy'])} "
            f"({flags['correct_agreements']}/{counts['flag_total']} aligned values)"
        ),
    ]

    failures = result.get("failures") or []
    lines.extend(["", f"Fixture discrepancies: {len(failures)}"])
    for failure in failures:
        test_name = failure.get("test_name")
        subject = f" [{test_name}]" if test_name else ""
        lines.append(
            f"  - {failure['case_id']}{subject} {failure['field']}: "
            f"{failure['gold']!r} -> {failure['predicted']!r} "
            f"({failure['reason']})"
        )

    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Score mocked extraction output against Scanora's synthetic dataset."
    )
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--predictions", type=Path, default=DEFAULT_PREDICTIONS)
    parser.add_argument(
        "--json",
        type=Path,
        default=None,
        help="Optional path to write the full machine-readable result.",
    )
    args = parser.parse_args(argv)

    result = run(args.dataset, args.predictions)
    print(format_summary(result))

    if args.json is not None:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(
            json.dumps(result, indent=2, ensure_ascii=True) + "\n",
            encoding="utf-8",
        )
        print(f"\nJSON written to {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
