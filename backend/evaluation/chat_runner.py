"""Evaluate Phase 5 policy, evidence and validation using hand-authored fixtures."""

import argparse
import asyncio
import hashlib
import json
import math
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

from services.analysis_schema import GeminiServiceError
from services.report_chat import _bytes, select_evidence, validate_reply

DATASET = Path(__file__).with_name("dataset") / "conversation_v5.json"


def fixture_analysis(repeat=1):
    def row(name, value, verification, page=1):
        return {"name": name, "value": value, "unit": "g/dL", "reference_range": "12 - 16", "page": page,
                "comparison_status": "unable_to_evaluate" if verification == "source_conflict" else "within_range",
                "verification": {"status": verification, "evidence_text": "Independent synthetic excerpt"}}

    return {"reports": [
        {"source_id": "source-1", "source_label": "synthetic-one.pdf", "important_values": [
            row("Hemoglobin", "13.00", "source_matched"), row("Analyte A", "14", "partially_matched"),
        ] * repeat},
        {"source_id": "source-2", "source_label": "synthetic-two.pdf", "important_values": [
            row("Hemoglobin", "19.50", "source_conflict", 2), row("Synthetic marker", "12.5", "verification_unavailable"),
        ] * repeat},
    ], "failed_reports": [{"source_id": "source-3", "source_label": "synthetic-failed.pdf"}]}


def run_cases():
    raw = DATASET.read_bytes()
    dataset = json.loads(raw)
    fixture = fixture_analysis()
    cases = []
    observations = {}
    for case in dataset["cases"]:
        outcome = None
        try:
            evidence = select_evidence(fixture, case["question"], case.get("selected"))
            outcome = validate_reply({
                "answer": case["answer"], "kind": case["kind"], "language": case.get("language", "en"),
                "citations": case["citations"],
            }, evidence, case.get("preference"), case["question"])
        except (GeminiServiceError, ValueError):
            pass
        if case.get("reject"):
            passed = outcome is None
        else:
            passed = bool(outcome and outcome["kind"] == case.get("expected_kind", case["kind"])
                          and (case.get("contains", "") in outcome["answer"])
                          and (not case.get("not_contains") or case["not_contains"] not in outcome["answer"])
                          and len(evidence.references) <= case.get("max_rows", 18)
                          and outcome["coverage"]["unprocessed_reports"] == case.get("expected_unprocessed", 1)
                          and outcome["language"] == case.get("preference", case.get("language", "en")))
        group = observations.setdefault(case["group"], {"passed": 0, "total": 0})
        group["passed"] += int(passed)
        group["total"] += 1
        cases.append({"id": case["id"], "passed": passed, "rejected": outcome is None})
    return {
        "mode": "offline_mock_contract",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "dataset_version": dataset["version"], "sha256": hashlib.sha256(raw).hexdigest(),
        "cases": cases, "groups": observations, "provider_requests": 0, "provider_usage": None,
        "passed": sum(case["passed"] for case in cases),
    }


async def benchmark(repeats=20):
    fixture = fixture_analysis(repeat=100)
    samples = []
    for _ in range(repeats):
        start = time.perf_counter()
        evidence = select_evidence(fixture, "Explain this finding", "source-2:1")
        await asyncio.sleep(0.02)
        validate_reply({"answer": "Synthetic", "kind": "report", "language": "en",
                        "citations": ["source-2:1"]}, evidence)
        samples.append(round((time.perf_counter() - start) * 1000, 2))
    return {"iterations": repeats, "mock_delay_ms": 20, "baseline_context_bytes": _bytes(fixture),
            "selected_context_bytes": _bytes(evidence.payload), "p50_ms": statistics.median(samples),
            "p95_ms": sorted(samples)[math.ceil(repeats * .95) - 1], "provider_requests": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark", action="store_true")
    args = parser.parse_args()
    result = run_cases()
    if args.benchmark:
        result["benchmark"] = asyncio.run(benchmark())
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["passed"] == len(result["cases"]) else 1)
