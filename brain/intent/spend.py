"""Spend guard (SEC-10).

With the API brain, cloud is the default path, so a hard token cap moves into
Phase 1. SpendGuard tracks tokens used per UTC day and blocks further cloud
calls once the cap is hit. Clock is injected for testability.
"""

from __future__ import annotations

import datetime
from typing import Callable, Optional


def _utc_today() -> datetime.date:
    return datetime.datetime.now(datetime.timezone.utc).date()


class SpendGuard:
    def __init__(self, daily_cap_tokens: int, clock: Callable[[], datetime.date] = _utc_today,
                 alert: Optional[Callable[[str], None]] = None, alert_at: float = 0.8):
        self.cap = int(daily_cap_tokens)
        self._clock = clock
        self._day = clock()
        self._used = 0
        # OBS-3: fire `alert` once per day when spend crosses alert_at (e.g. 80%)
        # of the cap, so an approaching cap is visible before it blocks calls.
        self._alert = alert
        self._alert_at = alert_at
        self._alerted = False

    def _rollover(self) -> None:
        today = self._clock()
        if today != self._day:
            self._day = today
            self._used = 0
            self._alerted = False

    @property
    def used(self) -> int:
        self._rollover()
        return self._used

    @property
    def remaining(self) -> int:
        return max(0, self.cap - self.used)

    def allow(self) -> bool:
        """True if there is budget left for another call."""
        return self.remaining > 0

    def record(self, tokens: int) -> None:
        self._rollover()
        self._used += max(0, int(tokens))
        self._maybe_alert()

    def _maybe_alert(self) -> None:
        if self._alerted or self.cap <= 0 or self._alert is None:
            return
        if self._used >= self._alert_at * self.cap:
            self._alerted = True
            pct = int(100 * self._used / self.cap)
            self._alert(f"Cloud spend at {pct}% of today's cap ({self._used}/{self.cap} tokens).")
