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
from services.report_chat import MAX_HISTORY_BYTES, _bytes, bounded_history, select_evidence, validate_reply

DATASET = Path(__file__).with_name("dataset") / "conversation_v5.json"


def fixture_analysis(repeat=1):
    def row(name, value, verification, page=1, *, unit="g/dL", reference="12 - 16"):
        return {"name": name, "value": value, "unit": unit, "reference_range": reference, "page": page,
                "comparison_status": "unable_to_evaluate" if verification == "source_conflict" else "within_range",
                "verification": {"status": verification, "evidence_text": "Independent synthetic excerpt"}}

    return {"reports": [
        {"source_id": "source-1", "source_label": "synthetic-one.pdf", "important_values": [
            row("Hemoglobin", "13.00", "source_matched"), row("Analyte A", "14", "partially_matched"),
            row("PCV", "41.00", "source_matched", unit="%", reference="36 - 46"),
        ] * repeat},
        {"source_id": "source-2", "source_label": "synthetic-two.pdf", "important_values": [
            row("Hemoglobin", "19.50", "source_conflict", 2), row("Synthetic marker", "12.5", "verification_unavailable"),
        ] * repeat},
    ], "failed_reports": [{"source_id": "source-3", "source_label": "synthetic-failed.pdf"}]}


def scenario_history(case):
    older = [{"role": "user", "content": "Synthetic older turn. " * 100}] * case.get("history_padding", 0)
    return bounded_history([*older, *case.get("history", [])])


def run_cases():
    raw = DATASET.read_bytes()
    dataset = json.loads(raw)
    fixture = fixture_analysis()
    cases = []
    observations = {}
    dimensions = {}
    for case in dataset["cases"]:
        outcome = None
        evidence = None
        history = scenario_history(case)
        try:
            evidence = select_evidence(fixture, case["question"], case.get("selected"), history=history)
            outcome = validate_reply({
                "answer": case["answer"], "kind": case["kind"], "language": case.get("language", "en"),
                "citations": case["citations"],
            }, evidence, case.get("preference"), case["question"])
        except (GeminiServiceError, ValueError):
            pass
        checks = {"contract": (outcome is None) == case.get("reject", False)}
        if evidence is not None:
            checks["report_grounding"] = (len(evidence.references) <= case.get("max_rows", 18)
                and evidence.intent == case.get("expected_intent", evidence.intent))
        if case.get("history_padding"):
            checks["history_budget"] = len(history) < 8 and _bytes(history) <= MAX_HISTORY_BYTES
        if outcome and not case.get("reject"):
            answer = outcome["answer"]
            references = [f'{citation["source_id"]}:{citation["ordinal"]}' for citation in outcome["citations"]]
            expected_kind = case.get("expected_kind", case["kind"])
            checks.update({
                "question_coverage": outcome["kind"] == expected_kind and (
                    outcome["coverage"]["unprocessed_reports"] == case.get("expected_unprocessed", 1)),
                "citation_relevance": references == (case["citations"] if expected_kind == "report" else []),
                "language_adherence": outcome["language"] == case.get("preference", case.get("language", "en")),
            })
            for dimension, fragments in case.get("expect_text", {}).items():
                checks[dimension] = checks.get(dimension, True) and all(fragment in answer for fragment in fragments)
            if "contains" in case or "not_contains" in case:
                dimension = case.get("text_dimension", "uncertainty_preservation")
                checks[dimension] = (checks.get(dimension, True) and case.get("contains", "") in answer
                    and (not case.get("not_contains") or case["not_contains"] not in answer))
            if "starts_with" in case:
                checks["direct_answer_relevance"] = answer.startswith(case["starts_with"])
            if "max_chars" in case:
                checks["appropriate_length"] = len(answer) <= case["max_chars"]
            if "once" in case:
                checks["unnecessary_repetition"] = answer.count(case["once"]) == 1
        for dimension, result in checks.items():
            score = dimensions.setdefault(dimension, {"passed": 0, "total": 0})
            score["passed"] += int(result)
            score["total"] += 1
        passed = all(checks.values())
        group = observations.setdefault(case["group"], {"passed": 0, "total": 0})
        group["passed"] += int(passed)
        group["total"] += 1
        cases.append({"id": case["id"], "passed": passed, "rejected": outcome is None, "checks": checks})
    return {
        "mode": "offline_mock_contract",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "dataset_version": dataset["version"], "sha256": hashlib.sha256(raw).hexdigest(),
        "cases": cases, "groups": observations, "dimensions": dimensions,
        "provider_requests": 0, "provider_usage": None,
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
