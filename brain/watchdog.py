"""Watchdog (FR-12, NFR-R2/R5, OBS-4).

Two jobs:
  1. Liveness — the Brain records a heartbeat each tick; if the last heartbeat is
     older than `down_after_s`, the watchdog fires a phone alert (NFR-R5) and
     publishes `degraded`/`down` on rafa/brain/status (OBS-4).
  2. Sub-service supervision — registered checks (broker, STT, TTS) are pinged;
     a failing one is restarted via its restart hook (NFR-R2).

The service manager (launchd/systemd, Restart=always) handles restarting the
Brain *process* itself; this watchdog handles in-process sub-services and the
"is the Brain even responding" alert. Clock + alert sink are injected so the
whole thing is unit-testable without real time or a real phone.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

log = logging.getLogger("rafa.watchdog")


@dataclass
class SubService:
    name: str
    check: Callable[[], bool]      # True = healthy
    restart: Callable[[], None]    # called when check() fails
    restarts: int = 0


@dataclass
class WatchdogState:
    last_heartbeat_s: float
    status: str = "up"             # 'up' | 'degraded' | 'down'
    alerts_sent: List[str] = field(default_factory=list)


class Watchdog:
    def __init__(self, *, down_after_s: float = 120.0,
                 alert: Optional[Callable[[str], None]] = None,
                 status_sink: Optional[Callable[[str], None]] = None,
                 clock: Callable[[], float] = time.monotonic):
        self._down_after = down_after_s
        self._alert = alert
        self._status_sink = status_sink
        self._clock = clock
        self._services: Dict[str, SubService] = {}
        self.state = WatchdogState(last_heartbeat_s=clock())

    def register(self, name: str, check, restart) -> None:
        self._services[name] = SubService(name, check, restart)

    def heartbeat(self) -> None:
        """Called by the Brain each tick to prove it is alive."""
        self.state.last_heartbeat_s = self._clock()
        if self.state.status != "up":
            self._set_status("up")

    def check_subservices(self) -> List[str]:
        """Ping every sub-service; restart the dead ones. Returns restarted names."""
        restarted = []
        for svc in self._services.values():
            try:
                healthy = svc.check()
            except Exception as exc:
                log.warning("check for %s raised: %s", svc.name, exc)
                healthy = False
            if not healthy:
                log.warning("sub-service %s unhealthy — restarting", svc.name)
                svc.restart()
                svc.restarts += 1
                restarted.append(svc.name)
        return restarted

    def tick(self) -> str:
        """Run one supervision cycle. Returns the current status string.

        Call this on an interval (e.g. every 30–60s). It restarts dead
        sub-services and, if the Brain heartbeat has gone stale, escalates to a
        phone alert exactly once per outage.
        """
        self.check_subservices()
        age = self._clock() - self.state.last_heartbeat_s
        if age >= self._down_after:
            if self.state.status != "down":
                self._set_status("down")
                self._fire_alert(
                    f"RAFA Brain unreachable for {int(age)}s — check the host.")
        elif age >= self._down_after / 2:
            if self.state.status == "up":
                self._set_status("degraded")
        return self.state.status

    # --- helpers -----------------------------------------------------------

    def _set_status(self, status: str) -> None:
        self.state.status = status
        log.info("watchdog status -> %s", status)
        if self._status_sink is not None:
            self._status_sink(status)

    def _fire_alert(self, message: str) -> None:
        self.state.alerts_sent.append(message)
        log.warning("ALERT: %s", message)
        if self._alert is not None:
            try:
                self._alert(message)
            except Exception as exc:  # an alert failure must not crash the loop
                log.error("alert delivery failed: %s", exc)
