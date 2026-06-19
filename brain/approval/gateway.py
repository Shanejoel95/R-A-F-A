"""Approval gateways — deliver a T3 request to the phone (TRD §7.2).

A gateway only *delivers* the request (push + Approve/Deny buttons). The user's
tap comes back asynchronously and is fed to ApprovalManager.resolve(); see
manager.py. Gateways are pluggable so Telegram (zero-infra, default) can be
swapped for self-hosted ntfy in Phase 4 without touching the manager.

SDK/network imports are guarded so importing this module never crashes a bare
install — a missing dependency raises only when you actually send.
"""

from __future__ import annotations

import logging
from typing import Callable, Optional, Protocol

log = logging.getLogger("rafa.approval")


class ApprovalGateway(Protocol):
    def send(self, request_id: str, summary: str, ttl_ms: int) -> None: ...


class LoggingGateway:
    """Dev/CI gateway: logs the request instead of pushing. Lets you exercise
    the full T3 flow offline by calling manager.resolve() yourself."""

    def __init__(self) -> None:
        self.sent: list = []

    def send(self, request_id: str, summary: str, ttl_ms: int) -> None:
        self.sent.append((request_id, summary, ttl_ms))
        log.info("APPROVAL REQUEST [%s] %s (ttl=%dms)", request_id, summary, ttl_ms)


class TelegramGateway:
    """Telegram Bot API gateway. Sends a message with inline Approve/Deny
    buttons whose callback_data carries the request_id. Pair with
    poll_updates() (or a webhook) to route taps back into the manager."""

    _API = "https://api.telegram.org/bot{token}/{method}"

    def __init__(self, token: str, chat_id: str):
        if not token or not chat_id:
            raise ValueError("Telegram token and chat_id required")
        self._token = token
        self._chat_id = chat_id
        self._offset = 0

    def _call(self, method: str, payload: dict) -> dict:
        try:
            import requests
        except ImportError as exc:  # pragma: no cover - P2 dependency
            raise RuntimeError("requests not installed (pip install requests)") from exc
        url = self._API.format(token=self._token, method=method)
        resp = requests.post(url, json=payload, timeout=10)
        resp.raise_for_status()
        return resp.json()

    def send(self, request_id: str, summary: str, ttl_ms: int) -> None:
        self._call("sendMessage", {
            "chat_id": self._chat_id,
            "text": f"🐾 RAFA needs approval:\n\n{summary}",
            "reply_markup": {"inline_keyboard": [[
                {"text": "✅ Approve", "callback_data": f"approved:{request_id}"},
                {"text": "❌ Deny", "callback_data": f"denied:{request_id}"},
            ]]},
        })

    def poll_updates(self, resolve: Callable[[str, str], None],
                     timeout_s: int = 30) -> None:
        """Long-poll getUpdates; on a button tap call resolve(request_id, result).
        Run this in the Brain's background loop. `result` ∈ {approved, denied}."""
        data = self._call("getUpdates", {"offset": self._offset, "timeout": timeout_s})
        for update in data.get("result", []):
            self._offset = update["update_id"] + 1
            cq = update.get("callback_query")
            if not cq:
                continue
            result, _, request_id = (cq.get("data") or "").partition(":")
            if result in ("approved", "denied") and request_id:
                resolve(request_id, result)
                self._call("answerCallbackQuery", {"callback_query_id": cq["id"]})


def from_config(token: Optional[str], chat_id: Optional[str]) -> ApprovalGateway:
    """Build the configured gateway, falling back to LoggingGateway in dev."""
    if token and chat_id:
        return TelegramGateway(token, chat_id)
    log.warning("No Telegram credentials set — using LoggingGateway (dev only).")
    return LoggingGateway()
