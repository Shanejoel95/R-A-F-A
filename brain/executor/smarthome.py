"""Smart-home hook (Phase 3 — STUB only, per PRD scope).

The PRD/TRD scope this version to *hooks only*: a thin Home Assistant REST
client so commands like "turn off the office light" have a home, but the full
smart-home suite is out of scope. Lock/unlock stays T3 (mobile approval).
"""

from __future__ import annotations

import logging

from brain.config import get_secret
from brain.executor.system import ExecResult

log = logging.getLogger("rafa.executor.smarthome")


class SmartHomeExecutor:
    def __init__(self):
        self._base = get_secret("HASS_URL")
        self._token = get_secret("HASS_TOKEN")

    @property
    def configured(self) -> bool:
        return bool(self._base and self._token)

    def call_service(self, domain: str, service: str, entity_id: str) -> ExecResult:
        if not self.configured:
            return ExecResult(False, "Smart home isn't connected yet.",
                              detail="no HASS_URL/HASS_TOKEN")
        try:
            import requests
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError("requests not installed") from exc
        resp = requests.post(
            f"{self._base}/api/services/{domain}/{service}",
            headers={"Authorization": f"Bearer {self._token}"},
            json={"entity_id": entity_id}, timeout=10)
        if resp.status_code >= 300:
            return ExecResult(False, "That smart-home command failed.",
                              detail=resp.text[:200])
        return ExecResult(True, "Done.")
