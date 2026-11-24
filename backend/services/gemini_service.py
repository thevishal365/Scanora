import asyncio
import copy
import hashlib
import json
import logging
import os
import random
import re
import time
from collections import OrderedDict

from google import genai
from google.genai import types

from env_loader import load_scanora_env
from report_upload import build_source_ids
from services.analysis_schema import (
    AnalysisResult,
    ChatAnswer,
    CHAT_DATA_BOUNDARY_RULE,
    CHAT_SYSTEM_INSTRUCTION,
    GeminiServiceError,
    SYSTEM_INSTRUCTION,
    USER_INSTRUCTION,
    parse_model_json,
    validate_analysis_payload,
)

logger = logging.getLogger("scanora.gemini")
REQUEST_TIMEOUT_MS = 120_000

# Retry configuration for transient errors (e.g. 503 UNAVAILABLE / high demand)
MAX_RETRIES = 3  # Up to 4 total attempts: delays 1s, 2s, 4s (+ jitter, capped 8s)
BASE_RETRY_DELAY = 1.0  # Initial delay in seconds
MAX_RETRY_DELAY = 8.0  # Maximum delay in seconds
RETRY_JITTER_MAX = 0.5  # Random jitter in seconds
ANALYSIS_CACHE_TTL_SECONDS = 60 * 60
ANALYSIS_CACHE_MAX_ENTRIES = 128
_ANALYSIS_CACHE: OrderedDict[str, tuple[float, dict]] = OrderedDict()


def _analysis_cache_key(
    content: bytes, mime_type: str, source_id: str, model: str
) -> str:
    digest = hashlib.sha256()
    for value in (model, SYSTEM_INSTRUCTION, USER_INSTRUCTION, source_id):
        encoded = value.encode("utf-8")
        digest.update(len(encoded).to_bytes(8, "big"))
        digest.update(encoded)
    encoded_mime = mime_type.encode("utf-8")
    digest.update(len(encoded_mime).to_bytes(8, "big"))
    digest.update(encoded_mime)
    digest.update(len(content).to_bytes(8, "big"))
    digest.update(content)
    return digest.hexdigest()


def _get_cached_analysis(key: str) -> dict | None:
    now = time.monotonic()
    for cached_key, (expires_at, _result) in list(_ANALYSIS_CACHE.items()):
        if expires_at <= now:
            del _ANALYSIS_CACHE[cached_key]
    cached = _ANALYSIS_CACHE.get(key)
    if cached is None:
        return None
    _ANALYSIS_CACHE.move_to_end(key)
    return copy.deepcopy(cached[1])


def _cache_analysis(key: str, analysis: dict) -> None:
    _ANALYSIS_CACHE[key] = (
        time.monotonic() + ANALYSIS_CACHE_TTL_SECONDS,
        copy.deepcopy(analysis),
    )
    _ANALYSIS_CACHE.move_to_end(key)
    while len(_ANALYSIS_CACHE) > ANALYSIS_CACHE_MAX_ENTRIES:
        _ANALYSIS_CACHE.popitem(last=False)


def reset_analysis_cache() -> None:
    """Clear the in-memory analysis cache (test hook)."""
    _ANALYSIS_CACHE.clear()


def _sanitize_error_text(text: str, api_key: str) -> str:
    cleaned = str(text)
    if api_key:
        cleaned = cleaned.replace(api_key, "[redacted]")
    cleaned = re.sub(r"key=[^&\s]+", "key=[redacted]", cleaned, flags=re.I)
    return cleaned[:500]


def _settings():
    load_scanora_env()
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    model = (os.getenv("GEMINI_MODEL") or "").strip()
    if not api_key or not model:
        raise GeminiServiceError("not_configured")
    return api_key, model


def _is_transient_error(error: Exception) -> bool:
    """Determine whether an error from Gemini is transient and eligible for retry."""
    code = getattr(error, "code", None)
    status = str(getattr(error, "status", None) or "").upper()
    message = str(getattr(error, "message", None) or error).lower()

    if code in (400, 401, 403, 404, 429) or status in {
        "INVALID_ARGUMENT",
        "UNAUTHENTICATED",
        "PERMISSION_DENIED",
        "NOT_FOUND",
        "RESOURCE_EXHAUSTED",
    }:
        return False

    # 503 / UNAVAILABLE / high demand, 500 / INTERNAL, 504 / DEADLINE_EXCEEDED, 502 / BAD_GATEWAY
    if code in (503, 500, 502, 504):
        return True
    if status in {"UNAVAILABLE", "INTERNAL", "DEADLINE_EXCEEDED"}:
        return True
    if "high demand" in message or "unavailable" in message or "temporarily overloaded" in message:
        return True
    return False


def _humanize_genai_error(error: Exception, api_key: str) -> GeminiServiceError:
    code = getattr(error, "code", None)
    status = getattr(error, "status", None)
    message = _sanitize_error_text(getattr(error, "message", None) or error, api_key)
    logger.error(
        "Gemini request failed type=%s http_code=%s status=%s message=%s",
        type(error).__name__,
        code,
        status,
        message,
    )
    lowered = message.lower()
    if code in (401, 403) or status in {"UNAUTHENTICATED", "PERMISSION_DENIED"}:
        return GeminiServiceError("auth")
    if code == 429 or status == "RESOURCE_EXHAUSTED" or "quota" in lowered:
        return GeminiServiceError("quota")
    if code == 404 or status == "NOT_FOUND" or "no longer available" in lowered:
        return GeminiServiceError("upstream")
    if code == 503 or status == "UNAVAILABLE":
        return GeminiServiceError("unavailable")
    if code == 400 or status == "INVALID_ARGUMENT":
        return GeminiServiceError("malformed_request")
    if (
        "high demand" in lowered
        or "temporarily overloaded" in lowered
        or "unavailable" in lowered
    ):
        return GeminiServiceError("unavailable")
    if "timeout" in lowered or "timed out" in lowered:
        return GeminiServiceError("timeout")
    if any(token in lowered for token in ("api key", "api_key", "permission", "unauth")):
        return GeminiServiceError("auth")
    return GeminiServiceError("upstream")


def _build_instruction(source_id: str) -> str:
    """Per-file instruction: exactly one source ID can be attached to the output."""
    return (
        f"{USER_INSTRUCTION}\n\n"
        f'This request contains one file with source_id "{source_id}". '
        "Return exactly one report object, and copy that source_id verbatim into it. "
        "Do not invent, omit, alter, or reuse a source ID."
    )


async def _analyze_single_file(
    client,
    content: bytes,
    mime_type: str,
    source_id: str,
    model: str,
    api_key: str,
) -> dict:
    """Extract one file in isolation so its values cannot leak into another file."""
    cache_key = _analysis_cache_key(content, mime_type, source_id, model)
    cached = _get_cached_analysis(cache_key)
    if cached is not None:
        return cached

    # Parts are sent with their exact MIME type ("image/jpeg", "image/png", or
    # "application/pdf"), so Gemini handles images and PDF documents natively.
    # Requires a Gemini model that supports document (PDF) input.
    parts = [
        types.Part.from_text(text=_build_instruction(source_id)),
        types.Part.from_bytes(data=content, mime_type=mime_type),
    ]

    response = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            response = await client.aio.models.generate_content(
                model=model,
                contents=parts,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    response_mime_type="application/json",
                    response_schema=AnalysisResult,
                    automatic_function_calling=types.AutomaticFunctionCallingConfig(
                        disable=True
                    ),
                ),
            )
            break
        except GeminiServiceError:
            raise
        except Exception as error:
            if _is_transient_error(error) and attempt < MAX_RETRIES:
                delay = min(MAX_RETRY_DELAY, BASE_RETRY_DELAY * (2 ** attempt)) + random.uniform(0, RETRY_JITTER_MAX)
                logger.warning(
                    "Gemini transient error on analyze (attempt %d/%d): %s. Retrying in %.2fs...",
                    attempt + 1,
                    MAX_RETRIES + 1,
                    _sanitize_error_text(getattr(error, "message", None) or error, api_key),
                    delay,
                )
                await asyncio.sleep(delay)
                continue
            logger.error(
                "Gemini analyze failed on attempt %d/%d (retries exhausted or non-retryable)",
                attempt + 1,
                MAX_RETRIES + 1,
            )
            raise _humanize_genai_error(error, api_key) from None

    parsed = getattr(response, "parsed", None)
    if parsed is not None:
        if hasattr(parsed, "model_dump"):
            analysis = validate_analysis_payload(parsed.model_dump(), [source_id])
        elif isinstance(parsed, dict):
            analysis = validate_analysis_payload(parsed, [source_id])
        else:
            analysis = None
    else:
        analysis = None

    if analysis is None:
        analysis = parse_model_json(getattr(response, "text", None), [source_id])
    _cache_analysis(cache_key, analysis)
    return analysis


async def analyze_report_files(
    files: list[tuple[bytes, str]],
    source_ids: list[str] | None = None,
) -> dict:
    if not files:
        raise GeminiServiceError("empty_response")

    # Source IDs are assigned by the upload layer (main.py) and echoed here
    # only as a fallback for direct callers. Original filenames are never
    # sent to the model; the opaque IDs are the provenance identity.
    ids = build_source_ids(len(files)) if source_ids is None else list(source_ids)
    if (
        len(ids) != len(files)
        or any(not isinstance(source_id, str) or not source_id.strip() for source_id in ids)
        or len(set(ids)) != len(ids)
    ):
        raise GeminiServiceError("invalid_response")

    api_key, model = _settings()
    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=REQUEST_TIMEOUT_MS),
    )

    # Each file is sent and validated on its own. A single source ID is valid
    # per call, so one report's values cannot be attributed to another file.
    analyses = []
    for (content, mime_type), source_id in zip(files, ids):
        analyses.append(
            await _analyze_single_file(
                client, content, mime_type, source_id, model, api_key
            )
        )

    if len(analyses) == 1:
        return copy.deepcopy(analyses[0])

    combined = {
        "overall_summary": "\n\n".join(
            analysis["overall_summary"] for analysis in analyses
        ),
        "reports": [
            report for analysis in analyses for report in analysis["reports"]
        ],
        "warnings": [
            warning for analysis in analyses for warning in analysis["warnings"]
        ],
    }
    return copy.deepcopy(combined)


CHAT_GUIDE = """The JSON below is the report context for this session. It comes from the user's currently uploaded reports.

Use the report context as the source of facts about the user's report. You may also provide
general educational medical information, clearly separated from report-supported facts.

Rules:
- Explain terms, values, and findings that appear in the context.
- Answer general educational questions about medical terms and concepts even when the report does not explain them.
- Clearly distinguish what the report states, general educational information, and possible explanations that are not confirmed in this user's case.
- When discussing causes or associated conditions, say "possible causes include", "can be associated with", or "may occur with"; never claim these apply to the user based on the report alone.
- If a value or range is not in the context, say you cannot determine that from the uploaded report. Do not guess.
- Do not invent values, units, reference ranges, or patient details.
- Do not diagnose, determine the cause of an abnormal result from the report alone, claim diagnostic certainty, prescribe medication, or recommend specific treatment or starting, stopping, or changing treatment.
- Do not present general possibilities as confirmed facts or overstate medical certainty.
- Do not pretend to be a doctor.
- Do not introduce new abnormal findings that are not supported by the context.
- Do not use external reference ranges to classify values.
- You may compare reports only using information actually present. If comparison is not possible, say so.
- If asked for a diagnosis, explain that you cannot determine a diagnosis from the report alone and that the user can discuss findings with a qualified healthcare professional.
"""
CHAT_GUIDE += "\n" + CHAT_DATA_BOUNDARY_RULE + "\n"

def _chat_client(api_key: str):
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=REQUEST_TIMEOUT_MS),
    )


async def answer_report_question(
    report_context: dict,
    history: list[dict],
    user_message: str,
) -> str:
    api_key, model = _settings()

    context_text = json.dumps(report_context, ensure_ascii=True)
    contents = [
        types.Content(
            role="user",
            parts=[types.Part.from_text(text=f"{CHAT_GUIDE}\n\n{context_text}")],
        ),
        types.Content(
            role="model",
            parts=[
                types.Part.from_text(
                    text="I will distinguish report-supported facts from general education and possible explanations, and will not diagnose or invent report values."
                )
            ],
        ),
    ]

    for item in history:
        role = "user" if item.get("role") == "user" else "model"
        text = str(item.get("content") or "").strip()
        if not text:
            continue
        contents.append(
            types.Content(role=role, parts=[types.Part.from_text(text=text)])
        )

    contents.append(
        types.Content(
            role="user",
            parts=[types.Part.from_text(text=user_message)],
        )
    )

    client = _chat_client(api_key)

    response = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            response = await client.aio.models.generate_content(
                model=model,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=CHAT_SYSTEM_INSTRUCTION,
                    response_mime_type="application/json",
                    response_schema=ChatAnswer,
                    automatic_function_calling=types.AutomaticFunctionCallingConfig(
                        disable=True
                    ),
                ),
            )
            break
        except GeminiServiceError:
            raise
        except Exception as error:
            if _is_transient_error(error) and attempt < MAX_RETRIES:
                delay = min(MAX_RETRY_DELAY, BASE_RETRY_DELAY * (2 ** attempt)) + random.uniform(0, RETRY_JITTER_MAX)
                logger.warning(
                    "Gemini transient error on chat (attempt %d/%d): %s. Retrying in %.2fs...",
                    attempt + 1,
                    MAX_RETRIES + 1,
                    _sanitize_error_text(getattr(error, "message", None) or error, api_key),
                    delay,
                )
                await asyncio.sleep(delay)
                continue
            logger.error(
                "Gemini chat failed on attempt %d/%d (retries exhausted or non-retryable)",
                attempt + 1,
                MAX_RETRIES + 1,
            )
            raise _humanize_genai_error(error, api_key) from None

    parsed = getattr(response, "parsed", None)
    if parsed is not None and hasattr(parsed, "answer"):
        answer = str(parsed.answer or "").strip()
        if answer:
            return answer

    if parsed is not None and isinstance(parsed, dict):
        answer = str(parsed.get("answer") or "").strip()
        if answer:
            return answer

    raw = getattr(response, "text", None)
    if not raw or not str(raw).strip():
        raise GeminiServiceError("empty_response")

    try:
        payload = json.loads(str(raw).strip())
    except json.JSONDecodeError:
        text = str(raw).strip()
        if text:
            return text
        raise GeminiServiceError("invalid_response") from None

    answer = str(payload.get("answer") or "").strip()
    if not answer:
        raise GeminiServiceError("invalid_response")
    return answer
