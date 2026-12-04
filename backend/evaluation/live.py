"""Explicitly authorized live evaluation using only bundled synthetic data."""

import argparse
import asyncio
import json
import logging
import os
import time
from collections import Counter
from pathlib import Path

from evaluation.source_fixtures import make_document
from evaluation.source_runner import load_dataset, summarize


def authorized_workload(args, environment):
    if not args.authorized or environment.get("SCANORA_ENABLE_LIVE_EVALUATION") != "1":
        raise ValueError("Live evaluation requires explicit authorization, --authorized and SCANORA_ENABLE_LIVE_EVALUATION=1.")
    if not 1 <= args.max_documents <= 9 or not args.max_documents <= args.max_requests <= 9:
        raise ValueError("Set an explicit bound of 1–9 documents and allow at least one request per selected document.")
    if not 1 <= args.max_bytes <= 10 * 1024 * 1024:
        raise ValueError("Set a positive total byte cap no greater than 10 MiB.")
    key = environment.get("SCANORA_EVAL_GEMINI_API_KEY", "").strip()
    model = environment.get("SCANORA_EVAL_GEMINI_MODEL", "").strip()
    if not key or not model:
        raise ValueError("Set dedicated SCANORA_EVAL_GEMINI_API_KEY and SCANORA_EVAL_GEMINI_MODEL credentials explicitly.")
    dataset, digest = load_dataset()
    documents = [(case, *make_document(case["kind"], case.get("pages", ())))
                 for case in dataset["cases"][:args.max_documents]]
    if sum(len(content) for _, content, _ in documents) > args.max_bytes:
        raise ValueError("The generated workload exceeds the configured byte cap.")
    return key, model, dataset, digest, documents


async def evaluate(args, environment):
    key, model, dataset, digest, documents = authorized_workload(args, environment)
    # Provider imports follow all authorization and workload checks.
    from services import gemini_service as provider
    from services.analysis_schema import GeminiServiceError

    for library in ("google.genai", "httpx", "httpcore", "pypdf", "PIL"):
        logging.getLogger(library).setLevel(logging.CRITICAL + 1)
    attempts, observations, latency = [], [], []
    failures = Counter()
    observation_scope = provider.provider_observer.set(attempts.append)
    try:
        async with provider._provider_client(key) as client:
            for case, content, mime in documents:
                if len(attempts) >= args.max_requests:
                    break
                start = time.monotonic()
                try:
                    analysis = await provider._analyze_single_file(client, content, mime, "source-1", model, retries=0)
                    observations.append((case, analysis["reports"][0]))
                except GeminiServiceError as error:
                    observations.append((case, {}))
                    failures[error.code] += 1
                    if error.code in {"auth", "not_configured", "quota"}:
                        break
                finally:
                    latency.append(round((time.monotonic() - start) * 1000))
    finally:
        provider.provider_observer.reset(observation_scope)
    result = summarize(dataset, digest, observations, offline=False)
    usage = {}
    for field in ("prompt_token_count", "candidates_token_count", "total_token_count"):
        present = [attempt[field] for attempt in attempts if attempt[field] is not None]
        usage[field] = {"observed_sum": sum(present) if present else None, "attempts_reporting": len(present)}
    result.update(
        model=model, prompt_version=provider.EXTRACTION_PROMPT_VERSION, provider_requests=len(attempts),
        provider_usage=usage, failures=dict(failures), per_document_latency_ms=latency,
    )
    result["configuration"].update(max_requests=args.max_requests, max_documents=args.max_documents,
                                   max_bytes=args.max_bytes, automatic_retries=0)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="This sends synthetic files to Google Gemini and can incur charges. Review provider data terms and budget first.",
    )
    parser.add_argument("--authorized", action="store_true", help="affirm explicit authorization for this live run")
    parser.add_argument("--max-requests", type=int, required=True)
    parser.add_argument("--max-documents", type=int, required=True)
    parser.add_argument("--max-bytes", type=int, required=True)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    try:
        output = json.dumps(asyncio.run(evaluate(args, os.environ)), indent=2)
    except ValueError as error:
        parser.error(str(error))
    except Exception:
        parser.exit(1, "Live evaluation stopped because the provider client could not complete the workload.\n")
    if args.json:
        args.json.write_text(output + "\n", encoding="utf-8")
    else:
        print(output)
