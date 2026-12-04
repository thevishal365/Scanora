"""Local provider attempt accounting, with no retained request contents."""

import time
from collections import deque
from contextvars import ContextVar

from services.analysis_schema import GeminiServiceError

provider_admission = ContextVar("provider_admission", default=None)


class ProviderLimits:
    def __init__(self, settings):
        self.settings = settings
        self.recent = deque()
        self.cooldown_until = 0.0
        self.consecutive_failures = 0

    def admit(self, owner):
        now = time.monotonic()
        if not self.settings.provider_enabled:
            raise GeminiServiceError("provider_paused")
        if now < self.cooldown_until:
            raise GeminiServiceError("provider_paused")
        while self.recent and self.recent[0] <= now - 60:
            self.recent.popleft()
        if (len(self.recent) >= self.settings.provider_attempts_per_minute
                or owner.provider_attempts >= self.settings.provider_attempts_per_session):
            raise GeminiServiceError("provider_budget")
        self.recent.append(now)
        owner.provider_attempts += 1

    def record(self, outcome):
        if outcome == "response":
            self.consecutive_failures = 0
        elif outcome in {"unavailable", "upstream", "timeout", "quota", "auth"}:
            self.consecutive_failures += 1
            if outcome in {"quota", "auth"} or self.consecutive_failures >= 6:
                self.cooldown_until = time.monotonic() + 30
                self.consecutive_failures = 0

    async def run(self, owner, work):
        token = provider_admission.set((self, owner))
        try:
            return await work
        finally:
            provider_admission.reset(token)
