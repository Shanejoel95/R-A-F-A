"""ntfy approval gateway (Phase 4, SEC-1 commercial-safe path).

Same contract as the Telegram gateway (TRD §7.2) but over a self-hostable ntfy
server, so a productized RAFA has an approval channel with no third-party bot
dependency. Push carries Approve/Deny actions that POST back the request_id +
result, which the Brain routes into ApprovalManager.resolve().

requests is imported lazily so the module loads on a bare install.
"""

from __future__ import annotations

import logging
from typing import Optional

log = logging.getLogger("rafa.approval")


class NtfyGateway:
    def __init__(self, topic_url: str, click_base: str, token: Optional[str] = None):
        # topic_url e.g. https://ntfy.sh/rafa-approvals  (use a long random topic
        # or self-host; the topic name is the only secret on ntfy.sh).
        # click_base is the Brain's own approval webhook base, reached over the
        # WireGuard/Tailscale tunnel (SEC-4) — never a public port.
        if not topic_url or not click_base:
            raise ValueError("ntfy topic_url and click_base required")
        self._topic = topic_url.rstrip("/")
        self._click = click_base.rstrip("/")
        self._token = token

    def send(self, request_id: str, summary: str, ttl_ms: int) -> None:
        try:
            import requests
        except ImportError as exc:  # pragma: no cover - P4 dependency
            raise RuntimeError("requests not installed") from exc
        headers = {
            "Title": "RAFA needs approval",
            "Tags": "dog,warning",
            "Priority": "high",
            # Two action buttons that call back into the Brain's tunnel webhook.
            "Actions": (
                f"http, Approve, {self._click}/approve?id={request_id}, method=POST, clear=true; "
                f"http, Deny, {self._click}/deny?id={request_id}, method=POST, clear=true"
            ),
        }
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        requests.post(self._topic, data=summary.encode("utf-8"), headers=headers, timeout=10)
