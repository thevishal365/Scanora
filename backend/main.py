import asyncio
import logging
import os
import time
from typing import Literal
from contextlib import asynccontextmanager
from hashlib import sha256
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from python_multipart.exceptions import MultipartParseError
from starlette.datastructures import Headers, UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from config import load_settings
from env_loader import load_scanora_env
from report_upload import (
    ALLOWED_EXTENSIONS, HUMAN_ERRORS, MAX_FILE_BYTES, MAX_FILES, MAX_TOTAL_BYTES,
    READ_CHUNK_BYTES, build_source_ids, extension_and_mime_agree,
    extension_error_message, file_extension, inspect_report, mime_for_extension,
    mime_is_allowed, safe_display_filename,
)
from services.analysis_schema import GeminiServiceError
from services.gemini_service import analyze_report_files, answer_report_question, generate_grounded_reply, report_progress
from services.report_chat import CHAT_CONTRACT_VERSION, REFERENCE_PATTERN, select_evidence, validate_reply
from services.provider_limits import ProviderLimits, provider_admission
from security_headers import SecurityHeaders
from session_state import MAX_ANALYSIS_WORKERS, MAX_CHAT_WORKERS, RESULT_STATES, SessionState, busy

load_scanora_env()
settings = load_settings()
state = SessionState(settings)
provider_limits = ProviderLimits(settings)
logger = logging.getLogger("scanora.api")
# These libraries can emit request URLs, document fragments or byte values.
for library in ("google.genai", "httpx", "httpcore", "pypdf", "PIL", "python_multipart"):
    logging.getLogger(library).setLevel(logging.CRITICAL + 1)

RATE_LIMIT_ANALYZE = (10, 60)
RATE_LIMIT_CHAT = (30, 60)
MAX_RATE_BUCKETS = 20_000
_RATE_LIMIT_STORE: dict[tuple[str, str], tuple[float, int]] = {}
MAX_UPLOAD_REQUEST = MAX_TOTAL_BYTES + 256 * 1024
MAX_JSON_REQUEST = 192 * 1024
MAX_UPLOADS = 4
MAX_INFLIGHT_API = 64
UPLOAD_SECONDS = 90
JSON_READ_SECONDS = 10
PROVIDER_ROUTES = {"/api/analyze", "/api/analyze/reserve", "/api/chat"}
PRIVATE_ROUTES = {
    ("DELETE", "/api/session"), ("POST", "/api/chat"), ("POST", "/api/chat/cancel"), ("POST", "/api/analyze"),
    *(("POST", f"/api/analyze/{action}") for action in ("reserve", "status", "cancel", "delete")),
}
_uploads = 0

GEMINI_ERROR_STATUS = {
    "provider_budget": 429, "provider_paused": 503,
    "not_configured": 503, "auth": 502, "timeout": 504,
    "invalid_response": 502, "empty_response": 502, "upstream": 502,
    "unavailable": 503, "quota": 429, "malformed_request": 400, "policy_blocked": 422,
}


def prune_rate_limits(now: float) -> None:
    for key, (deadline, _) in tuple(_RATE_LIMIT_STORE.items()):
        if deadline <= now:
            del _RATE_LIMIT_STORE[key]


def check_rate_limit(request: Request, endpoint: str, limit: int, window: int) -> None:
    now = time.monotonic()
    key = (endpoint, request.client.host if request.client else "unknown")
    deadline, count = _RATE_LIMIT_STORE.get(key, (0, 0))
    if deadline <= now:
        if len(_RATE_LIMIT_STORE) >= MAX_RATE_BUCKETS:
            prune_rate_limits(now)
            if key not in _RATE_LIMIT_STORE and len(_RATE_LIMIT_STORE) >= MAX_RATE_BUCKETS:
                raise busy()
        deadline, count = now + window, 0
    if count >= limit:
        raise HTTPException(429, HUMAN_ERRORS["rate_limited"], headers={"Retry-After": str(window)})
    _RATE_LIMIT_STORE[key] = (deadline, count + 1)


async def sweep() -> None:
    while True:
        await asyncio.sleep(settings.cleanup_seconds)
        state.prune()
        prune_rate_limits(time.monotonic())


@asynccontextmanager
async def lifespan(_app):
    _app.state.accepting = True
    sweeper = asyncio.create_task(sweep())
    try:
        yield
    finally:
        _app.state.accepting = False
        sweeper.cancel()
        await asyncio.gather(sweeper, return_exceptions=True)
        await state.close()
        _RATE_LIMIT_STORE.clear()


class RequestProtection:
    """Cap the actual ASGI stream, including requests without Content-Length."""

    def __init__(self, app):
        self.app = app
        self.inflight = 0

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope["path"]
        root = scope.get("root_path", "").rstrip("/")
        if root and path.startswith(f"{root}/"):
            path = path[len(root):]
        if not path.startswith("/api/"):
            await self.app(scope, receive, send)
            return
        start = time.monotonic()
        request_id = uuid4().hex
        status = 500
        size = 0
        body_complete = False
        is_upload = path == "/api/analyze"
        limit = MAX_UPLOAD_REQUEST if is_upload else MAX_JSON_REQUEST
        headers = Headers(scope=scope)

        async def capped_receive():
            nonlocal size, body_complete
            if is_upload or body_complete:
                message = await receive()
            else:
                try:
                    async with asyncio.timeout(max(0, JSON_READ_SECONDS - (time.monotonic() - start))):
                        message = await receive()
                except TimeoutError:
                    raise HTTPException(408, "The request took too long. Please try again.") from None
            if message["type"] == "http.request" and not message.get("more_body", False):
                body_complete = True
            size += len(message.get("body", b""))
            if size > limit:
                raise HTTPException(413, HUMAN_ERRORS["total_too_large"] if is_upload else HUMAN_ERRORS["body_too_large"])
            return message

        async def protected_send(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message["headers"] = [
                    *message.get("headers", []),
                    (b"cache-control", b"no-store"),
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-request-id", request_id.encode("ascii")),
                ]
            await send(message)

        try:
            if (scope["method"], path) in PRIVATE_ROUTES:
                state.session(session_token(headers))
            if scope["method"] == "POST" and path in PROVIDER_ROUTES and not settings.provider_enabled:
                raise HTTPException(503, HUMAN_ERRORS["provider_paused"])
            length = headers.get("content-length")
            if length is not None and (not length.isascii() or not length.isdecimal() or len(length) > 20):
                await JSONResponse({"detail": HUMAN_ERRORS["malformed"]}, 400)(scope, receive, protected_send)
            elif length is not None and int(length) > limit:
                detail = HUMAN_ERRORS["total_too_large"] if is_upload else HUMAN_ERRORS["body_too_large"]
                await JSONResponse({"detail": detail}, 413)(scope, receive, protected_send)
            else:
                if self.inflight >= MAX_INFLIGHT_API:
                    raise busy()
                self.inflight += 1
                try:
                    await self.app(scope, capped_receive, protected_send)
                finally:
                    self.inflight -= 1
        except HTTPException as error:
            await JSONResponse({"detail": error.detail}, error.status_code, error.headers)(scope, receive, protected_send)
        finally:
            logger.info("API request id=%s status=%d duration_ms=%.0f", request_id, status, (time.monotonic() - start) * 1000)


production = settings.environment == "production"
app = FastAPI(title="Scanora", lifespan=lifespan, docs_url=None if production else "/docs",
              redoc_url=None if production else "/redoc", openapi_url=None if production else "/openapi.json")
app.add_middleware(RequestProtection)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.origins),
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Scanora-Task", "X-Scanora-Retry-Task", "X-Scanora-Retry-Source"],
)
app.add_middleware(SecurityHeaders, enforce_csp=production)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_request: Request, _exc: RequestValidationError):
    return JSONResponse({"detail": HUMAN_ERRORS["malformed"]}, 400)


def session_token(headers: Headers) -> str:
    scheme, _, token = headers.get("authorization", "").partition(" ")
    return token if scheme.lower() == "bearer" and len(token) == 43 else ""


@app.get("/api/health")
async def health():
    return {"status": "ok", "message": "Scanora backend is running"}


@app.get("/api/ready")
async def readiness(request: Request):
    ready = getattr(request.app.state, "accepting", False) and settings.provider_enabled and all(
        os.getenv(name, "").strip() for name in ("GEMINI_API_KEY", "GEMINI_MODEL")
    )
    return JSONResponse({"status": "ready" if ready else "unavailable"}, 200 if ready else 503)


@app.get("/api/privacy")
async def privacy():
    return {"session_seconds": settings.session_seconds, "result_seconds": settings.result_seconds}


@app.post("/api/session", status_code=201)
async def create_session(request: Request):
    check_rate_limit(request, "session", 20, 60)
    return {"session_token": state.create_session(), **await privacy()}


@app.delete("/api/session", status_code=204)
async def delete_session(request: Request):
    token = session_token(request.headers)
    state.session(token)
    state.delete_session(token)
    return Response(status_code=204)


class TaskRequest(BaseModel):
    task_id: str = Field(min_length=1, max_length=64)


@app.post("/api/analyze/reserve", status_code=201)
async def reserve_analysis(request: Request):
    owner = state.session(session_token(request.headers))
    check_rate_limit(request, "reserve", *RATE_LIMIT_ANALYZE)
    return {"task_id": state.reserve(owner), "status": "queued"}


async def read_upload_capped(upload: UploadFile, remaining: int) -> bytes:
    chunks = []
    size = 0
    while chunk := await upload.read(READ_CHUNK_BYTES):
        size += len(chunk)
        if size > MAX_FILE_BYTES:
            raise HTTPException(413, HUMAN_ERRORS["too_large"])
        if size > remaining:
            raise HTTPException(413, HUMAN_ERRORS["total_too_large"])
        chunks.append(chunk)
    return b"".join(chunks)


class ReportMultipartParser(MultiPartParser):
    complete = False

    def on_end(self) -> None:
        self.complete = True

    async def require_closing_boundary(self, stream):
        async for chunk in stream:
            yield chunk
        if not self.complete:
            raise MultiPartException("Incomplete multipart upload.")

    async def parse(self):
        # Raise while Starlette still owns cleanup of partially parsed files.
        self.stream = self.require_closing_boundary(self.stream)
        return await super().parse()


async def inspect_upload(content: bytes, mime_type: str) -> str | None:
    # Native asyncio cancellation cannot stop a running parser thread. Keep
    # the upload slot until it exits, even after revoking the task.
    inspection = asyncio.create_task(asyncio.to_thread(inspect_report, content, mime_type))
    cancelled = False
    while not inspection.done():
        try:
            await asyncio.shield(inspection)
        except asyncio.CancelledError:
            cancelled = True
    if cancelled:
        inspection.exception()
        raise asyncio.CancelledError
    return inspection.result()


async def validated_uploads(request: Request):
    if not request.headers.get("content-type", "").lower().startswith("multipart/form-data"):
        raise HTTPException(400, HUMAN_ERRORS["no_files"])
    try:
        form = await ReportMultipartParser(
            request.headers, request.stream(), max_files=MAX_FILES, max_fields=0,
        ).parse()
    except MultiPartException as error:
        if error.message.startswith("Too many files."):
            raise HTTPException(413, HUMAN_ERRORS["too_many_files"]) from None
        raise HTTPException(400, HUMAN_ERRORS["malformed"]) from None
    except MultipartParseError:
        raise HTTPException(400, HUMAN_ERRORS["malformed"]) from None

    try:
        files = form.getlist("files")
        if not files or len(files) != len(form.multi_items()):
            raise HTTPException(400, HUMAN_ERRORS["no_files"])
        parts = []
        total = 0
        source_ids = build_source_ids(len(files))
        labels = {}
        for source_id, upload in zip(source_ids, files):
            if not isinstance(upload, UploadFile):
                raise HTTPException(400, HUMAN_ERRORS["malformed"])
            extension = file_extension(upload.filename)
            mime_type = (upload.content_type or "").lower()
            if extension not in ALLOWED_EXTENSIONS:
                raise HTTPException(400, extension_error_message(upload.filename))
            if not mime_is_allowed(mime_type) or not extension_and_mime_agree(extension, mime_type):
                raise HTTPException(400, HUMAN_ERRORS["unsupported"])
            content = await read_upload_capped(upload, MAX_TOTAL_BYTES - total)
            if not content:
                raise HTTPException(400, HUMAN_ERRORS["empty"])
            total += len(content)
            parts.append((content, mime_for_extension(extension)))
            labels[source_id] = safe_display_filename(upload.filename)

        # Enforce byte limits for the entire request before inspecting any file.
        for content, mime_type in parts:
            detail = await inspect_upload(content, mime_type)
            if detail:
                status = 413 if detail == HUMAN_ERRORS["complex_file"] else 400
                raise HTTPException(status, detail)
        return parts, source_ids, labels
    finally:
        await form.close()


def merge_retried_report(parent, analysis):
    source_id = analysis["reports"][0]["source_id"]
    previous = parent.analysis
    reports = sorted([*previous["reports"], *analysis["reports"]],
                     key=lambda report: int(report["source_id"].removeprefix("source-")))
    failures = [report for report in previous["failed_reports"] if report["source_id"] != source_id]
    return {
        "overall_summary": "\n\n".join(report["summary"] for report in reports),
        "reports": reports,
        "warnings": [*previous.get("warnings", []), *analysis.get("warnings", [])],
        **({"failed_reports": failures} if failures else {}),
    }


async def run_analysis(task, file_parts, source_ids, source_labels, retry_parent=None):
    if task.status != "queued":
        return
    task.status = "processing"
    logger.info("Analysis task state=processing")
    def update_progress(source_id, status):
        if task.status == "processing":
            task.report_states[source_id] = status

    progress_scope = report_progress.set(update_progress)
    started_at = time.monotonic()
    try:
        async with asyncio.timeout_at(task.deadline):
            analysis = await provider_limits.run(task.owner, analyze_report_files(file_parts, source_ids))
        for report in analysis["reports"]:
            report["source_label"] = source_labels.get(report["source_id"], "report")
        failures = analysis.get("failed_reports", [])
        for failure in failures:
            source_id = failure["source_id"]
            failure["source_label"] = source_labels[source_id]
            failure["error"] = HUMAN_ERRORS.get(failure["error_code"], HUMAN_ERRORS["upstream"])
            task.report_states[source_id] = "failed"
        failed_ids = {report["source_id"] for report in failures}
        digests = {source_id: sha256(content).digest()
                   for source_id, (content, _) in zip(source_ids, file_parts) if source_id in failed_ids}
        if retry_parent:
            if retry_parent.analysis is None or retry_parent.deadline <= time.monotonic():
                state.finish(task, "expired")
                return
            analysis = merge_retried_report(retry_parent, analysis)
            digests = {source_id: digest for source_id, digest in retry_parent.failed_digests.items()
                       if source_id not in source_ids}
        state.finish(task, "partially_completed" if analysis.get("failed_reports") else "completed", analysis=analysis,
                     retain_until=retry_parent.deadline if retry_parent else None)
        if task.status in RESULT_STATES:
            task.failed_digests = digests
    except TimeoutError:
        state.finish(task, "expired")
    except GeminiServiceError as error:
        state.finish(task, "failed", error=HUMAN_ERRORS.get(error.code, HUMAN_ERRORS["upstream"]),
                     error_status=GEMINI_ERROR_STATUS.get(error.code, 502))
    except Exception:
        logger.error("Analysis failed category=unexpected")
        state.finish(task, "failed", error=HUMAN_ERRORS["processing"], error_status=500)
    finally:
        report_progress.reset(progress_scope)
        logger.info("Analysis finished state=%s report_count=%d elapsed_ms=%d",
                    task.status, len(source_ids), round((time.monotonic() - started_at) * 1000))


@app.post("/api/analyze", status_code=202)
async def analyze(request: Request):
    global _uploads
    token = session_token(request.headers)
    owner = state.session(token)
    check_rate_limit(request, "analyze", *RATE_LIMIT_ANALYZE)
    task_id = request.headers.get("x-scanora-task")
    task = state.task(task_id, owner) if task_id else None
    retry_parent_id = request.headers.get("x-scanora-retry-task")
    retry_source = request.headers.get("x-scanora-retry-source")
    retry_parent = None
    if retry_parent_id is not None or retry_source is not None:
        if not retry_parent_id or not retry_source or retry_parent_id == task_id:
            raise HTTPException(400, "Choose one failed report to retry.")
        retry_parent = state.task(retry_parent_id, owner)
        if retry_source not in retry_parent.failed_digests:
            raise HTTPException(409, "This report is no longer available to retry.")
        existing_retry = state.tasks.get(retry_parent.retry_task_id)
        if existing_retry and (existing_retry.status not in RESULT_STATES or existing_retry.retry_source_id != retry_source):
            raise HTTPException(409, "This report already has a retry in progress or an updated analysis.")
    if task and (task.status != "queued" or task.worker or task.upload_worker):
        raise HTTPException(409, "This analysis can no longer accept files.")
    if _uploads >= MAX_UPLOADS or len(state.analysis_workers) >= MAX_ANALYSIS_WORKERS:
        raise busy()
    upload_worker = asyncio.create_task(validated_uploads(request))
    owner.uploads.add(upload_worker)
    if task:
        task.deadline = min(owner.deadline, time.monotonic() + UPLOAD_SECONDS)
        task.upload_worker = upload_worker
    _uploads += 1
    try:
        deadline = min(owner.deadline, task.deadline) if task else owner.deadline
        file_parts, source_ids, labels = await asyncio.wait_for(
            upload_worker, timeout=max(0, min(UPLOAD_SECONDS, deadline - time.monotonic())),
        )
        state.session(token)
        if retry_parent is not None:
            if state.task(retry_parent_id, owner) is not retry_parent:
                raise HTTPException(409, "This report is no longer available to retry.")
            if len(file_parts) != 1 or sha256(file_parts[0][0]).digest() != retry_parent.failed_digests.get(retry_source):
                raise HTTPException(409, "Select the original failed report file to retry.")
            existing_id = retry_parent.retry_task_id
            existing_retry = state.tasks.get(existing_id)
            if existing_retry is not None:
                if existing_retry.status in RESULT_STATES and existing_retry.retry_source_id == retry_source:
                    return {"task_id": existing_id, "status": existing_retry.status}
                raise HTTPException(409, "This report already has a retry in progress or an updated analysis.")
            source_ids = [retry_source]
            labels = {retry_source: next(item["source_label"] for item in retry_parent.analysis["failed_reports"]
                                         if item["source_id"] == retry_source)}
        if not task_id:
            task_id = state.reserve(owner)
        task = state.task(task_id, owner)
        if task.status != "queued":
            raise HTTPException(409, "This analysis can no longer accept files.")
        if len(state.analysis_workers) >= MAX_ANALYSIS_WORKERS:
            raise busy()
        owner.unused_deadline = None
        task.deadline = min(owner.deadline, time.monotonic() + settings.execution_seconds)
        task.report_states = dict.fromkeys(source_ids, "queued")
        if retry_parent is not None:
            task.deadline = min(task.deadline, retry_parent.deadline)
            task.retry_parent_id = retry_parent_id
            task.retry_source_id = retry_source
            retry_parent.retry_task_id = task_id
        worker = asyncio.create_task(run_analysis(task, file_parts, source_ids, labels, retry_parent))
        task.worker = worker
        state.analysis_workers.add(worker)

        def release_analysis_slot(finished):
            state.analysis_workers.discard(finished)
            task.worker = None
            if retry_parent and task.status not in RESULT_STATES and retry_parent.retry_task_id == task_id:
                retry_parent.retry_task_id = None

        worker.add_done_callback(release_analysis_slot)
        return {"task_id": task_id, "status": "queued"}
    except TimeoutError:
        if task:
            state.cancel(task, "expired")
        raise HTTPException(408, "The report upload timed out. Please try again.") from None
    except asyncio.CancelledError:
        if asyncio.current_task().cancelling():
            raise
        raise HTTPException(409, "This analysis can no longer accept files.") from None
    except HTTPException:
        raise
    except Exception:
        logger.warning("Upload rejected category=malformed")
        raise HTTPException(400, HUMAN_ERRORS["malformed"]) from None
    finally:
        if task and task.upload_worker is upload_worker:
            task.upload_worker = None
        owner.uploads.discard(upload_worker)
        _uploads -= 1


@app.post("/api/analyze/status")
async def analysis_status(payload: TaskRequest, request: Request):
    owner = state.session(session_token(request.headers))
    task = state.task(payload.task_id, owner)
    result = {"task_id": payload.task_id, "status": task.status}
    states = tuple(task.report_states.values())
    if states and task.status not in {"cancelled", "expired"}:
        result["progress"] = {"total": len(states), **dict.fromkeys(
            ("queued", "processing", "completed", "failed", "cancelled", "expired"), 0)}
        for report_state in states:
            result["progress"][report_state] += 1
    if task.status in RESULT_STATES:
        result.update(success=True, analysis=task.analysis, analysis_id=task.analysis_id,
                      expires_in_seconds=max(0, task.deadline - time.monotonic()))
    elif task.status == "failed":
        result.update(error=task.error, error_status=task.error_status)
    return result


@app.post("/api/analyze/cancel")
async def cancel_analysis(payload: TaskRequest, request: Request):
    owner = state.session(session_token(request.headers))
    task = state.task(payload.task_id, owner)
    state.cancel(task)
    return {"status": task.status}


@app.post("/api/analyze/delete", status_code=204)
async def delete_analysis(payload: TaskRequest, request: Request):
    owner = state.session(session_token(request.headers))
    task = state.task(payload.task_id, owner)
    state.delete_task(payload.task_id, task)
    return Response(status_code=204)


class ChatTurn(BaseModel):
    role: str
    content: str


MAX_CHAT_HISTORY = 20
MAX_CHAT_MESSAGE = 2000


async def wait_for_disconnect(request: Request):
    while (await request.receive())["type"] != "http.disconnect":
        pass


class ChatRequest(BaseModel):
    analysis_id: str = Field(default="", max_length=64)
    messages: list[ChatTurn] = Field(default_factory=list)
    message: str
    version: Literal[1, 2] = 1
    generation_id: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9-]{8,64}$")
    measurement_id: str | None = Field(default=None, pattern=REFERENCE_PATTERN)
    language: Literal["en", "hi", "hi-Latn"] | None = None


class ChatCancellation(BaseModel):
    analysis_id: str = Field(min_length=1, max_length=64)
    generation_id: str = Field(pattern=r"^[a-zA-Z0-9-]{8,64}$")


CHAT_ERROR_DETAIL = {
    **{code: HUMAN_ERRORS[code] for code in GEMINI_ERROR_STATUS},
    "timeout": HUMAN_ERRORS["chat_timeout"],
    "invalid_response": HUMAN_ERRORS["chat_invalid"],
    "empty_response": HUMAN_ERRORS["chat_invalid"],
    "upstream": HUMAN_ERRORS["chat_upstream"],
}


@app.post("/api/chat")
async def chat(payload: ChatRequest, request: Request):
    owner = state.session(session_token(request.headers))
    check_rate_limit(request, "chat", *RATE_LIMIT_CHAT)
    message = payload.message.strip()
    if not message:
        raise HTTPException(400, HUMAN_ERRORS["chat_empty"])
    if len(message) > MAX_CHAT_MESSAGE:
        raise HTTPException(400, "Please keep your question shorter so it can be answered clearly.")
    if not payload.analysis_id.strip():
        raise HTTPException(400, HUMAN_ERRORS["chat_context"])
    task = state.context(payload.analysis_id, owner)
    generation = payload.generation_id
    structured = payload.version == CHAT_CONTRACT_VERSION
    if structured and not generation:
        raise HTTPException(400, "This conversation request is missing its message identifier.")
    if generation and (generation in task.chat_generations or generation in task.retired_chat_ids):
        raise HTTPException(409, "This conversation request has already ended or is in progress.")
    if len(state.chat_workers) >= MAX_CHAT_WORKERS or task.chat_workers or task.chat_generations:
        raise busy()
    history = [
        {"role": turn.role.strip().lower(), "content": turn.content.strip()[:MAX_CHAT_MESSAGE]}
        for turn in payload.messages[-MAX_CHAT_HISTORY:]
        if turn.role.strip().lower() in {"user", "assistant"} and turn.content.strip()
    ]
    if structured:
        try:
            evidence = select_evidence(task.analysis, message, payload.measurement_id, history=history)
        except ValueError:
            raise HTTPException(400, "This measurement is no longer available in the current analysis.") from None
        work = generate_grounded_reply(evidence.payload, history, message, payload.language)
    else:
        work = answer_report_question(legacy_chat_context(task), history, message)
    token = provider_admission.set((provider_limits, owner))
    try:
        worker = asyncio.create_task(work)
    finally:
        provider_admission.reset(token)
    state.chat_workers.add(worker)
    task.chat_workers.add(worker)
    if generation:
        task.chat_generations[generation] = worker
    started = time.monotonic()
    outcome = "cancelled"

    def release_chat_slot(finished):
        state.chat_workers.discard(finished)
        task.chat_workers.discard(finished)
        if not finished.cancelled():
            finished.exception()

    worker.add_done_callback(release_chat_slot)
    disconnect = asyncio.create_task(wait_for_disconnect(request))
    try:
        done, _ = await asyncio.wait(
            {worker, disconnect}, timeout=max(0, min(120, task.deadline - time.monotonic())),
            return_when=asyncio.FIRST_COMPLETED,
        )
        if not done:
            raise TimeoutError
        if disconnect in done:
            disconnect.result()
            return Response(status_code=204)
        if generation in task.stopped_chat_ids:
            raise HTTPException(409, "This conversation request was stopped.")
        answer = worker.result()
        state.session(session_token(request.headers))
        state.context(payload.analysis_id, owner)
        if structured:
            response = validate_reply(answer, evidence, payload.language, message)
            response.update(version=CHAT_CONTRACT_VERSION, analysis_version=task.analysis_id, generation_id=generation)
        else:
            response = {"answer": answer}
        outcome = "completed"
        return response
    except asyncio.CancelledError:
        if asyncio.current_task().cancelling():
            raise
        if generation in task.stopped_chat_ids:
            raise HTTPException(409, "This conversation request was stopped.") from None
        raise HTTPException(404, HUMAN_ERRORS["chat_expired"]) from None
    except TimeoutError:
        outcome = "timeout"
        raise HTTPException(504, HUMAN_ERRORS["chat_timeout"]) from None
    except GeminiServiceError as error:
        outcome = error.code
        raise HTTPException(GEMINI_ERROR_STATUS.get(error.code, 502),
                            CHAT_ERROR_DETAIL.get(error.code, HUMAN_ERRORS["chat_upstream"])) from None
    except HTTPException:
        raise
    except Exception:
        outcome = "unexpected"
        raise HTTPException(500, HUMAN_ERRORS["chat_upstream"]) from None
    finally:
        disconnect.cancel()
        if not worker.done() and not worker.cancelling():
            worker.cancel()
        if generation:
            task.chat_generations.pop(generation, None)
            task.stopped_chat_ids.discard(generation)
            if generation not in task.retired_chat_ids:
                task.retired_chat_ids.append(generation)
        logger.info("Chat completed outcome=%s duration_ms=%d", outcome, round((time.monotonic() - started) * 1000))


@app.post("/api/chat/cancel")
async def cancel_chat(payload: ChatCancellation, request: Request):
    owner = state.session(session_token(request.headers))
    task = state.context(payload.analysis_id, owner)
    check_rate_limit(request, "chat_cancel", *RATE_LIMIT_CHAT)
    if payload.generation_id not in task.retired_chat_ids:
        task.retired_chat_ids.append(payload.generation_id)
    if worker := task.chat_generations.get(payload.generation_id):
        task.stopped_chat_ids.add(payload.generation_id)
        if not worker.done() and not worker.cancelling():
            worker.cancel()
    return Response(status_code=204)


def legacy_chat_context(task):
    report_context = {
        **{key: value for key, value in task.analysis.items() if key != "failed_reports"},
        "reports": [
            {**{key: value for key, value in report.items() if key not in {"source_label", "important_values"}},
             "important_values": [
                 {**measurement, "verification": {
                     key: item for key, item in measurement["verification"].items() if key != "evidence_text"
                 }} if "verification" in measurement else measurement
                 for measurement in report["important_values"]
             ]}
            for report in task.analysis["reports"]
        ],
    }
    if failed_reports := task.analysis.get("failed_reports"):
        report_context["unprocessed_report_count"] = len(failed_reports)
    return report_context
