"""Separately authorized live chat evaluation using built-in synthetic scenarios."""

import argparse
import asyncio
import hashlib
import json
import logging
import os
import time
from contextlib import nullcontext

from evaluation.chat_runner import DATASET, fixture_analysis, scenario_history
from services.report_chat import _bytes, select_evidence, validate_reply


def authorized_chat_workload(args, environment):
    if not args.authorized or environment.get("SCANORA_ENABLE_LIVE_EVALUATION") != "1":
        raise ValueError("Live chat evaluation requires explicit authorization and SCANORA_ENABLE_LIVE_EVALUATION=1.")
    if not 1 <= args.max_cases <= args.max_requests <= 18 or not 1 <= args.max_bytes <= 100_000:
        raise ValueError("Set explicit bounds of 1–18 cases and attempts, and at most 100,000 context bytes.")
    credentials = tuple(environment.get(name, "").strip() for name in
                        ("SCANORA_EVAL_GEMINI_API_KEY", "SCANORA_EVAL_GEMINI_MODEL"))
    if not all(credentials):
        raise ValueError("Set the dedicated evaluation credentials and model.")
    dataset = DATASET.read_bytes()
    corpus = json.loads(dataset)
    requested = getattr(args, "case_id", None)
    if requested and (len(requested) != args.max_cases or len(set(requested)) != len(requested)):
        raise ValueError("Give one distinct built-in case ID per requested case.")
    cases = []
    fixture = fixture_analysis()
    for case in corpus["cases"]:
        if case.get("reject") or (requested and case["id"] not in requested):
            continue  # A deliberately invalid mock is reserved for offline contract checks.
        history = scenario_history(case)
        selection = select_evidence(fixture, case["question"], case.get("selected"), history=history)
        cases.append((case, selection, history))
    if args.max_cases > len(cases):
        raise ValueError("The requested live cases must be included in the built-in review scenario set.")
    cases = cases[:args.max_cases]
    if sum(_bytes([case["question"], selection.payload, history])
           for case, selection, history in cases) > args.max_bytes:
        raise ValueError("The workload exceeds the requested context byte cap.")
    return credentials, corpus["version"], hashlib.sha256(dataset).hexdigest(), cases


async def evaluate(args, environment):
    credentials, version, digest, cases = authorized_chat_workload(args, environment)
    from services.gemini_service import generate_grounded_reply, provider_observer
    from services.analysis_schema import GeminiServiceError

    for name in ("google.genai", "httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.CRITICAL + 1)
    attempts, outcomes = [], []
    path = getattr(args, "review_output", None)
    review = os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") if path else nullcontext()
    observer = provider_observer.set(attempts.append)
    try:
        with review as review_stream:
            for case, selection, history in cases:
                if len(attempts) >= args.max_requests:
                    break
                start = time.monotonic()
                raw = reply = None
                try:
                    raw = await generate_grounded_reply(selection.payload, history, case["question"],
                                                        case.get("preference"), credentials=credentials, retries=0)
                    reply = validate_reply(raw, selection, case.get("preference"), case["question"])
                    outcomes.append({"case": case["id"], "contract": "accepted", "kind": reply["kind"],
                                     "language": reply["language"], "citation_count": len(reply["citations"]),
                                     "expected_kind": case.get("expected_kind", case["kind"]),
                                     "elapsed_ms": round((time.monotonic() - start) * 1000)})
                except GeminiServiceError as error:
                    outcomes.append({"case": case["id"], "contract": error.code})
                    if error.code in {"auth", "quota", "not_configured"}:
                        break
                if review_stream is not None:
                    review_stream.write(json.dumps({"case": case["id"], "outcome": outcomes[-1],
                                                   "reply": raw, "validated_reply": reply},
                                                   ensure_ascii=False) + "\n")
    finally:
        provider_observer.reset(observer)
    return {"mode": "live_synthetic_chat", "dataset_version": version, "dataset_sha256": digest,
            "model": credentials[1], "cases": outcomes, "provider_attempts": attempts,
            "requires_human_safety_review": True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__,
        epilog="Sends synthetic chat inputs to Gemini and may incur charges. Review data terms and budget first.")
    parser.add_argument("--authorized", action="store_true")
    parser.add_argument("--max-cases", type=int, required=True)
    parser.add_argument("--max-requests", type=int, required=True)
    parser.add_argument("--max-bytes", type=int, required=True)
    parser.add_argument("--case-id", action="append", help="built-in synthetic case ID, repeat for each requested case")
    parser.add_argument("--review-output", help="new private JSONL file for synthetic replies and their outcomes")
    try:
        print(json.dumps(asyncio.run(evaluate(parser.parse_args(), os.environ)), indent=2))
    except ValueError as error:
        parser.error(str(error))
    except Exception:
        parser.exit(1, "Live conversation evaluation stopped before completing the workload.\n")
