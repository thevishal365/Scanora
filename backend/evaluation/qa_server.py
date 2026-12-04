"""Serve the production build and real analysis path with a fake Gemini SDK."""

import argparse
import asyncio
import json
import os
import re
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import uvicorn
from starlette.staticfiles import StaticFiles

from evaluation.source_fixtures import make_document
from evaluation.source_runner import synthetic_payload


def measurement(name, value, *, unit="g/dL", reference="12 - 16", page=1, flag=None):
    return {"name": name, "value": value, "unit": unit, "reference_range": reference, "page": page,
            "printed_flag": flag, "extraction_status": "clear", "evidence_text": f"{name} {value}"}


def build_fixtures(directory):
    native, _ = make_document("native", (
        ("SYNTHETIC PANEL", "Analyte A | 13.00 | g/dL | 12 - 16 |",
         "Analyte B | 9.00 | g/dL | 12 - 16 | L",
         "Synthetic screen | Trace | | |", "PCV | 41.00 | % | 36 - 46 |"),
        ("SECOND SYNTHETIC PAGE", "Analyte C | 8.00 | g/dL | 12 - 16 |"),
    ))
    retry, _ = make_document("native", (("RETRY FIXTURE", "Recovered analyte | 14.00 | g/dL | 12 - 16 |"),))
    image, _ = make_document("image", (("Synthetic image result: 5.00 mg/L",),))
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "synthetic-panel.pdf").write_bytes(native + b"\n% NATIVE_FIXTURE\n")
    (directory / "synthetic-retry.pdf").write_bytes(retry + b"\n% RETRY_FIXTURE\n")
    (directory / "synthetic-slow.pdf").write_bytes(retry + b"\n% SLOW_FIXTURE\n")
    (directory / "synthetic-image.png").write_bytes(image)


def app_with_fake_sdk(dist, chat_fixtures=False, production_policy=False, browser_fixtures=True):
    # Disable dotenv and replace provider construction before starting ASGI.
    os.environ.update(PYTHON_DOTENV_DISABLED="1", SCANORA_ENV="development",
                      SCANORA_REPORT_CONCURRENCY="2", SCANORA_PROVIDER_CONCURRENCY="4",
                      SCANORA_PROVIDER_ENABLED="1")
    import main
    from services import gemini_service as provider
    from security_headers import SecurityHeaders

    if browser_fixtures:
        main.RATE_LIMIT_ANALYZE = (80, 60)
    counters = Counter()

    class FakeModels:
        async def generate_content(self, *, contents, **_):
            if not hasattr(contents[0], "inline_data"):
                counters["chat"] += 1
                if not chat_fixtures:
                    return SimpleNamespace(parsed={"answer": "Synthetic educational answer.", "kind": "education",
                                                   "language": "en", "citations": []})
                context = json.loads(contents[0].parts[0].text.split("\n", 1)[1])
                current = json.loads(contents[0].parts[2].text.split("\n", 1)[1])
                question = current["question"]
                requested_language = current["language_preference"]
                if "Slow response" in question:
                    await asyncio.sleep(8)
                if "Retry scenario" in question:
                    counters["chat_retry"] += 1
                    if counters["chat_retry"] == 1:
                        return SimpleNamespace(text="invalid response")
                await asyncio.sleep(0.32)
                selected = context["selected_measurement"]
                if question == "What is PCV?":
                    assert context["question_intent"] == "education" and not context["measurements"]
                    return SimpleNamespace(parsed={"answer": "PCV stands for packed cell volume, also called hematocrit.",
                                                   "kind": "education", "language": "en", "citations": []})
                if question == "What is my PCV value?":
                    row = next(item for item in context["measurements"] if item["name"] == "PCV")
                    return SimpleNamespace(parsed={"answer": "The result was ninety-nine.", "kind": "report",
                                                   "language": "en", "citations": [row["measurement"]]})
                if selected:
                    row = next(item for item in context["measurements"] if item["measurement"] == selected)
                    if row["verification"]["status"] == "source_conflict":
                        answer = ("The extracted value disagrees with the native PDF text. "
                                  "Scanora withheld the range comparison. Check the original report.\n\n"
                                  "**Questions to discuss**\n\n- Which value should be used?\n- Does the printed interval apply?")
                    else:
                        answer = "The result was extracted from the image. **Independent verification is unavailable.** Compare it with the original."
                    return SimpleNamespace(parsed={"answer": answer, "kind": "report", "language": "en",
                                                   "citations": [selected]})
                if requested_language == "hi" or any("\u0900" <= char <= "\u097f" for char in question):
                    answer = "लैब रिपोर्ट में दिया गया संदर्भ अंतराल तुलना में मदद करता है।\n\n**मूल रिपोर्ट देखें।** दवा या इलाज पर निर्णय के लिए अपने चिकित्सक से बात करें।"
                    return SimpleNamespace(parsed={"answer": answer, "kind": "education", "language": "hi", "citations": []})
                if requested_language == "hi-Latn":
                    answer = "Printed reference range result ko samajhne mein madad karta hai. **Original report check karein.**"
                    return SimpleNamespace(parsed={"answer": answer, "kind": "education", "language": "hi-Latn", "citations": []})
                answer = "Synthetic educational answer."
                if "Long" in question:
                    answer = ("## Understanding the printout\n\n**Reference intervals** can depend on the laboratory.\n\n"
                              + "\n".join(["- Ask how the printed interval applies and compare your original."] * 16)
                              + "\n\n> If information is missing, ask the laboratory for clarification.")
                if "Which reports" in question:
                    return SimpleNamespace(parsed={"answer": "Only successfully processed reports are in this conversation.",
                                                   "kind": "insufficient", "language": "en", "citations": []})
                return SimpleNamespace(parsed={"answer": answer, "kind": "education", "language": "en", "citations": []})
            data = contents[1].inline_data.data
            source_id = re.search(r'source_id "(source-\d+)"', contents[0].text)[1]
            if b"SLOW_FIXTURE" in data:
                counters["slow"] += 1
                await asyncio.sleep(10)
                rows = []
            elif b"RETRY_FIXTURE" in data:
                counters["retry"] += 1
                await asyncio.sleep(1.35)
                if counters["retry"] == 1:
                    return SimpleNamespace(text="{malformed")
                rows = [measurement("Recovered analyte", "14.00")]
            elif b"NATIVE_FIXTURE" in data:
                counters["native"] += 1
                await asyncio.sleep(0.20)
                rows = [
                    measurement("Analyte A", "13.00"),
                    measurement("Analyte B", "19.50", flag="L"),
                    measurement("Synthetic screen", "Trace", unit="Not shown", reference="Not shown"),
                    measurement("Analyte C", "8.00", page=None),
                    measurement("PCV", "41.00", unit="%", reference="36 - 46"),
                ]
            else:
                counters["image"] += 1
                await asyncio.sleep(0.7)
                rows = [measurement("Synthetic image analyte", "5.00", unit="mg/L", reference="<3")]
            payload = synthetic_payload(rows)
            payload["reports"][0]["source_id"] = source_id
            return SimpleNamespace(parsed=payload, usage_metadata=None)

    class FakeClient:
        def __init__(self, **_):
            self.aio = self
            self.models = FakeModels()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

    provider._settings = lambda: ("synthetic-only", "mock")
    provider.genai.Client = FakeClient

    @main.app.get("/qa/provider-counts", include_in_schema=False)
    async def provider_counts():
        return dict(counters)

    main.app.mount("/", StaticFiles(directory=dist, html=True))
    if production_policy:
        return SecurityHeaders(main.app, enforce_csp=True)
    return main.app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8180)
    parser.add_argument("--dist", type=Path, required=True)
    parser.add_argument("--fixtures", type=Path, required=True)
    parser.add_argument("--chat-fixtures", action="store_true")
    parser.add_argument("--production-policy", action="store_true")
    parser.add_argument("--ssl-certfile", type=Path)
    parser.add_argument("--ssl-keyfile", type=Path)
    args = parser.parse_args()
    build_fixtures(args.fixtures)
    uvicorn.run(app_with_fake_sdk(args.dist, args.chat_fixtures, args.production_policy),
                host="127.0.0.1", port=args.port, access_log=False,
                ssl_certfile=args.ssl_certfile, ssl_keyfile=args.ssl_keyfile)
