"""Controlled provider-delay benchmark. All provider functions are mocked."""

import argparse
import asyncio
import json
import math
import os
import platform
import statistics
import time
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import patch

from evaluation.source_fixtures import make_document
from evaluation.source_runner import synthetic_payload
from services import gemini_service
from services.document_text import acquire_text
from services.evidence_verification import verify_report


async def run(repeats=5, delay=0.06, concurrency=2, file_counts=(1, 4, 8)):
    results = []
    for file_count in file_counts:
        samples = []
        report_samples = []
        active = peak = requests = 0

        @asynccontextmanager
        async def client(_):
            yield object()

        async def document(_client, _file, _mime, source_id, _model):
            nonlocal active, peak, requests
            active += 1
            requests += 1
            peak = max(peak, active)
            started = time.perf_counter()
            try:
                await asyncio.sleep(delay)
                return {"overall_summary": "Synthetic", "reports": [{"source_id": source_id}], "warnings": []}
            finally:
                active -= 1
                report_samples.append(round((time.perf_counter() - started) * 1000, 1))

        files = [(b"synthetic", "image/png")] * file_count
        with (
            patch.dict(os.environ, {"SCANORA_REPORT_CONCURRENCY": str(concurrency)}),
            patch.object(gemini_service, "_settings", return_value=("synthetic", "mock")),
            patch.object(gemini_service, "_provider_client", client),
            patch.object(gemini_service, "_analyze_single_file", document),
        ):
            for _ in range(repeats):
                start = time.perf_counter()
                await gemini_service.analyze_report_files(files)
                samples.append(round((time.perf_counter() - start) * 1000, 1))
        results.append({"files": file_count, "median_ms": statistics.median(samples), "samples_ms": samples,
                        "p95_ms": sorted(samples)[math.ceil(0.95 * len(samples)) - 1],
                        "median_report_ms": statistics.median(report_samples),
                        "reports_per_second": round(1000 * requests / sum(samples), 1),
                        "peak_requests": peak, "requests": requests, "retries": 0, "provider_usage": None})
    return {"mode": "mock", "python": platform.python_version(), "delay_ms": delay * 1000,
            "concurrency": concurrency, "results": results}


async def fault_scenarios():
    source_row = ["Analyte A | 13.0 | g/dL | 12 - 16 |"]
    native = make_document("native", (source_row,))
    image = make_document("image", (("Synthetic result",),))
    raw = {"name": "Analyte A", "value": "13.0", "unit": "g/dL", "reference_range": "12 - 16",
           "page": 1, "extraction_status": "clear"}
    attempts = {}
    in_flight, peak = 0, 0
    reached_slots = asyncio.Event()
    cancel_mode = False

    class Unavailable(Exception):
        code = 503

    class FakeModels:
        async def generate_content(self, *, contents, **_):
            nonlocal in_flight, peak
            source_id = contents[0].text.rsplit('source_id "', 1)[1].split('"', 1)[0]
            attempts[source_id] = attempts.get(source_id, 0) + 1
            in_flight += 1
            peak = max(peak, in_flight)
            if in_flight == 2:
                reached_slots.set()
            try:
                if cancel_mode:
                    await asyncio.Future()
                await asyncio.sleep(0.03)
                if source_id == "source-2" and attempts[source_id] == 1:
                    raise Unavailable
                if source_id == "source-3":
                    return SimpleNamespace(text="not JSON")
                payload = synthetic_payload([raw])
                payload["reports"][0]["source_id"] = source_id
                return SimpleNamespace(parsed=payload)
            finally:
                in_flight -= 1

    @asynccontextmanager
    async def fake_client(_key):
        yield SimpleNamespace(models=FakeModels())

    with (
        patch.dict(os.environ, {"SCANORA_REPORT_CONCURRENCY": "2"}),
        patch.object(gemini_service, "_provider_client", fake_client),
        patch.object(gemini_service, "_settings", return_value=("synthetic", "mock")),
        patch.object(gemini_service, "BASE_RETRY_DELAY", 0.01),
        patch.object(gemini_service, "RETRY_JITTER_MAX", 0),
    ):
        start = time.perf_counter()
        batch = await gemini_service.analyze_report_files([native, image, image])
        partial = {"elapsed_ms": round((time.perf_counter() - start) * 1000, 1),
                   "successful": len(batch["reports"]), "failed": len(batch["failed_reports"]),
                   "attempts": sum(attempts.values()), "retries": sum(attempts.values()) - len(attempts),
                   "peak": peak}
        attempts.clear()
        reached_slots.clear()
        cancel_mode = True
        task = asyncio.create_task(gemini_service.analyze_report_files([image] * 3))
        await asyncio.wait_for(reached_slots.wait(), 2)
        start = time.perf_counter()
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        cancellation = {"elapsed_ms": round((time.perf_counter() - start) * 1000, 2),
                        "attempts": sum(attempts.values()), "published_result": not task.cancelled()}
    return {"partial_mixed_pdf_image": partial, "local_cancellation": cancellation}


def native_overhead(repeats):
    native, mime = make_document("native", (("Analyte A | 13.0 | g/dL | 12 - 16 |",),) * 24)
    parsing, verification = [], []
    for _ in range(repeats):
        begin = time.perf_counter()
        document = acquire_text(native, mime)
        acquired = time.perf_counter()
        report = {"important_values": [
            {"name": "Analyte A", "value": "13.0", "unit": "g/dL", "reference_range": "12 - 16",
             "page": page, "extraction_status": "clear"} for page in range(1, 25)
        ]}
        verify_report(report, document)
        parsing.append(round((acquired - begin) * 1000, 2))
        verification.append(round((time.perf_counter() - acquired) * 1000, 2))
    return {"pages": 24, "bytes": len(native), "native_text_median_ms": statistics.median(parsing),
            "verification_median_ms": statistics.median(verification)}


async def benchmark(args):
    if args.scenarios:
        return {
            "scheduling": await run(args.repeats, concurrency=args.concurrency, file_counts=(1, 3, 5, 10)),
            "faults": [await fault_scenarios() for _ in range(args.repeats)],
            "native_text_overhead": native_overhead(args.repeats),
        }
    return await run(args.repeats, concurrency=args.concurrency)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--concurrency", type=int, choices=range(1, 5), default=2)
    parser.add_argument("--scenarios", action="store_true", help="also measure native text, retry, partial results and cancellation")
    args = parser.parse_args()
    if not 1 <= args.repeats <= 100:
        parser.error("--repeats must be between 1 and 100")
    print(json.dumps(asyncio.run(benchmark(args)), indent=2))
