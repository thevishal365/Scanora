import asyncio
import json
import logging
import secrets
import time
from collections import deque
from dataclasses import dataclass, field

from fastapi import HTTPException

from config import Settings
from report_upload import HUMAN_ERRORS

logger = logging.getLogger("scanora.tasks")
ACTIVE = {"queued", "processing"}
RESULT_STATES = {"completed", "partially_completed"}
MAX_SESSIONS = 512
MAX_TASKS = 128
MAX_SESSION_TASKS = 12
MAX_ANALYSIS_WORKERS = 4
MAX_CHAT_WORKERS = 8
MAX_RESULT_BYTES = 1024 * 1024
MAX_RETAINED_RESULT_BYTES = 32 * MAX_RESULT_BYTES
RESERVATION_SECONDS = 60
EMPTY_RESULT_SECONDS = 60


def busy() -> HTTPException:
    return HTTPException(503, "Scanora is busy. Please wait a moment and try again.", headers={"Retry-After": "5"})


@dataclass(eq=False)
class Session:
    deadline: float
    unused_deadline: float | None = None
    task_ids: set[str] = field(default_factory=set)
    uploads: set[asyncio.Task] = field(default_factory=set)
    provider_attempts: int = 0

    def expired(self, now: float) -> bool:
        return self.deadline <= now or (
            self.unused_deadline is not None and self.unused_deadline <= now and not self.uploads
        )


@dataclass(eq=False)
class AnalysisTask:
    owner: Session
    deadline: float
    status: str = "queued"
    worker: asyncio.Task | None = None
    upload_worker: asyncio.Task | None = None
    analysis_id: str | None = None
    analysis: dict | None = None
    analysis_bytes: int = 0
    error: str | None = None
    error_status: int | None = None
    chat_workers: set[asyncio.Task] = field(default_factory=set)
    chat_generations: dict[str, asyncio.Task] = field(default_factory=dict)
    stopped_chat_ids: set[str] = field(default_factory=set)
    retired_chat_ids: deque[str] = field(default_factory=lambda: deque(maxlen=64))
    report_states: dict[str, str] = field(default_factory=dict)
    failed_digests: dict[str, bytes] = field(default_factory=dict)
    retry_task_id: str | None = None
    retry_parent_id: str | None = None
    retry_source_id: str | None = None


class SessionState:
    """Single event loop owns all mutations. Methods never yield between checks and writes."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.sessions: dict[str, Session] = {}
        self.tasks: dict[str, AnalysisTask] = {}
        self.contexts: dict[str, AnalysisTask] = {}
        self.analysis_workers: set[asyncio.Task] = set()
        self.chat_workers: set[asyncio.Task] = set()
        self.retained_result_bytes = 0

    def create_session(self) -> str:
        self.prune()
        if len(self.sessions) >= MAX_SESSIONS:
            raise busy()
        now = time.monotonic()
        token = secrets.token_urlsafe(32)
        self.sessions[token] = Session(now + self.settings.session_seconds, now + RESERVATION_SECONDS)
        return token

    def session(self, token: str) -> Session:
        session = self.sessions.get(token)
        if session and session.expired(time.monotonic()):
            self.delete_session(token)
            session = None
        if session is None:
            raise HTTPException(401, "Your Scanora session has expired. Please start a new scan.", headers={"WWW-Authenticate": "Bearer"})
        return session

    def delete_session(self, token: str) -> None:
        session = self.sessions.pop(token)
        for task_id in tuple(session.task_ids):
            self.delete_task(task_id, self.tasks[task_id])
        for worker in session.uploads:
            if not worker.cancelling():
                worker.cancel()

    def reserve(self, owner: Session) -> str:
        self.prune()
        if len(self.tasks) >= MAX_TASKS or len(owner.task_ids) >= MAX_SESSION_TASKS:
            raise busy()
        task_id = secrets.token_urlsafe(24)
        owner.task_ids.add(task_id)
        deadline = min(owner.deadline, time.monotonic() + RESERVATION_SECONDS)
        self.tasks[task_id] = AnalysisTask(owner, deadline)
        return task_id

    def task(self, task_id: str, owner: Session) -> AnalysisTask:
        self.prune()
        task = self.tasks.get(task_id)
        if task is None or task.owner is not owner:
            raise HTTPException(404, "Analysis task not found or expired.")
        return task

    def context(self, analysis_id: str, owner: Session) -> AnalysisTask:
        self.prune()
        task = self.contexts.get(analysis_id)
        if task is None or task.owner is not owner:
            raise HTTPException(404, HUMAN_ERRORS["chat_expired"])
        return task

    def finish(self, task: AnalysisTask, status: str, *, analysis=None, error=None, error_status=None,
               retain_until=None) -> None:
        if task.status not in ACTIVE:
            return
        now = time.monotonic()
        analysis_bytes = 0
        if min(task.deadline, task.owner.deadline) <= now:
            status = "expired"
        if status in RESULT_STATES:
            analysis_bytes = len(json.dumps(analysis, ensure_ascii=True))
            if analysis_bytes > MAX_RESULT_BYTES:
                status, error, error_status = "failed", HUMAN_ERRORS["invalid_response"], 502
            elif self.retained_result_bytes + analysis_bytes > MAX_RETAINED_RESULT_BYTES:
                status = "failed"
                failure = busy()
                error, error_status = failure.detail, failure.status_code
        task.status = status
        retention = self.settings.result_seconds if status in RESULT_STATES else EMPTY_RESULT_SECONDS
        task.deadline = min(task.owner.deadline, now + retention)
        if status in RESULT_STATES:
            if retain_until is not None:
                task.deadline = min(task.deadline, retain_until)
            task.analysis_id = secrets.token_urlsafe(32)
            task.analysis = analysis
            task.analysis_bytes = analysis_bytes
            self.retained_result_bytes += analysis_bytes
            self.contexts[task.analysis_id] = task
        elif status == "failed":
            task.error, task.error_status = error, error_status
        for source_id, report_state in task.report_states.items():
            if report_state in ACTIVE:
                task.report_states[source_id] = status if status not in RESULT_STATES else "completed"
        logger.info("Analysis task state=%s", status)

    def cancel(self, task: AnalysisTask, status: str = "cancelled") -> None:
        if task.status in ACTIVE:
            self.finish(task, status)
            if task.worker is not None:
                task.worker.cancel()
            if task.upload_worker is not None and not task.upload_worker.cancelling():
                task.upload_worker.cancel()

    def delete_task(self, task_id: str, task: AnalysisTask) -> None:
        self.cancel(task)
        if task.retry_task_id and (retry := self.tasks.get(task.retry_task_id)):
            self.cancel(retry)
        if task.retry_parent_id and (parent := self.tasks.get(task.retry_parent_id)):
            if parent.retry_task_id == task_id:
                parent.retry_task_id = None
        if task.analysis_id is not None:
            self.contexts.pop(task.analysis_id, None)
        task.analysis = None
        self.retained_result_bytes -= task.analysis_bytes
        task.analysis_bytes = 0
        task.failed_digests.clear()
        for worker in task.chat_workers:
            if not worker.cancelling():
                worker.cancel()
        task.owner.task_ids.discard(task_id)
        del self.tasks[task_id]

    def prune(self) -> None:
        now = time.monotonic()
        for token, session in tuple(self.sessions.items()):
            if session.expired(now):
                self.delete_session(token)
        for task_id, task in tuple(self.tasks.items()):
            if task.deadline <= now:
                if task.status in ACTIVE:
                    self.cancel(task, "expired")
                else:
                    self.delete_task(task_id, task)

    async def close(self) -> None:
        workers = self.analysis_workers | self.chat_workers
        for session in self.sessions.values():
            workers.update(session.uploads)
        for token in tuple(self.sessions):
            self.delete_session(token)
        if workers:
            _, pending = await asyncio.wait(workers, timeout=self.settings.shutdown_seconds)
            if pending:
                logger.warning("Shutdown grace elapsed pending_workers=%d", len(pending))
