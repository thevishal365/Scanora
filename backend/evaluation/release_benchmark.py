"""Bounded in-process release load test with synthetic uploads and fake Gemini."""

import asyncio
import json
import math
import time
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx

from evaluation.qa_server import app_with_fake_sdk, build_fixtures


async def run():
    with TemporaryDirectory(prefix="scanora-release-") as scratch:
        fixtures = Path(scratch)
        build_fixtures(fixtures)
        app = app_with_fake_sdk(Path(__file__).resolve().parents[2] / "frontend" / "dist", browser_fixtures=False)
        pdf = (fixtures / "synthetic-panel.pdf").read_bytes()
        image = (fixtures / "synthetic-image.png").read_bytes()
        pdf_body, startxref, pdf_end = pdf.rpartition(b"startxref")
        padding = b"% padding\n" * (9 * 1024 * 1024 // len(b"% padding\n"))
        large_pdf = [("files", ("padded.pdf", pdf_body + padding + startxref + pdf_end, "application/pdf"))]

        def batch(count):
            files = [("files", (f"report-{index}.pdf", pdf, "application/pdf")) for index in range(count - 1)]
            return [*files, ("files", ("report.png", image, "image/png"))]

        async with app.router.lifespan_context(app), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://local.invalid"
        ) as client:
            async def workload(client, files, with_chat=False):
                started = time.perf_counter()
                session = await client.post("/api/session")
                if session.status_code != 201:
                    return session.status_code, None
                auth = {"Authorization": "Bearer " + session.json()["session_token"]}
                try:
                    upload = await client.post("/api/analyze", headers=auth, files=files)
                    if upload.status_code != 202:
                        return upload.status_code, None
                    task = {"task_id": upload.json()["task_id"]}
                    for _ in range(150):
                        response = await client.post("/api/analyze/status", headers=auth, json=task)
                        if response.status_code != 200:
                            return response.status_code, None
                        status = response.json()
                        if status["status"] == "completed":
                            if with_chat:
                                turn = "Synthetic conversation history. " * 40
                                history = [{"role": role, "content": turn}
                                           for _ in range(10) for role in ("user", "assistant")]
                                chat = await client.post("/api/chat", headers=auth, json={
                                    "analysis_id": status["analysis_id"], "generation_id": "synthetic-benchmark",
                                    "message": "What is a reference interval?", "version": 2, "messages": history,
                                })
                                if chat.status_code != 200:
                                    return chat.status_code, None
                            return 200, round((time.perf_counter() - started) * 1000, 1)
                        if status["status"] not in {"queued", "processing"}:
                            return status["status"], None
                        await asyncio.sleep(.02)
                    return "timeout", None
                finally:
                    await client.delete("/api/session", headers=auth)

            results = {}
            one, three, ten = (batch(count) for count in (1, 3, 10))
            workloads = {
                "one_file": [(one, False)],
                "mixed_three": [(three, False)],
                "maximum_count": [(ten, False)],
                "concurrent_three": [(three, False)] * 3,
                "burst_over_admission": [(one, False)] * 6,
                "large_pdf": [(large_pdf, False)],
                "concurrent_analysis_and_chat": [(ten, False), (one, True)],
            }
            for index, (name, operations) in enumerate(workloads.items()):
                samples, statuses = [], Counter()
                started = time.perf_counter()
                cpu_started = time.process_time()
                # Distinct synthetic peers preserve the normal API rate limits.
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app, client=(f"192.0.2.{index + 1}", 12345)),
                    base_url="http://local.invalid",
                ) as workload_client:
                    completed = await asyncio.gather(*(workload(workload_client, *operation) for operation in operations))
                    for status, elapsed in completed:
                        statuses[str(status)] += 1
                        if elapsed is not None:
                            samples.append(elapsed)
                samples.sort()
                results[name] = {"status_counts": dict(statuses), "samples_ms": samples,
                                 "p50_ms": samples[math.ceil(len(samples) * .50) - 1] if samples else None,
                                 "p95_ms": samples[math.ceil(len(samples) * .95) - 1] if samples else None,
                                 "wall_ms": round((time.perf_counter() - started) * 1000, 1),
                                 "process_cpu_ms": round((time.process_time() - cpu_started) * 1000, 1)}
            counts = (await client.get("/qa/provider-counts")).json()
            from main import state
            if state.sessions or state.tasks or state.retained_result_bytes:
                raise RuntimeError("Synthetic release workloads left retained session data.")
    return {"mode": "synthetic_in_process", "workloads": results, "large_pdf_bytes": len(large_pdf[0][1][1]),
            "mock_provider_attempts": sum(counts.values())}


if __name__ == "__main__":
    print(json.dumps(asyncio.run(run()), indent=2))
