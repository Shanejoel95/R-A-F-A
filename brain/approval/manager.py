"""Approval manager — the T3 man-in-the-middle (FR-7, FR-8, SEC-8; TRD §8).

Ties together the signed token (tokens.py), the delivery gateway (gateway.py),
and persistence (memory.store). One request flows:

    request(txn_id, summary)  -> issues a signed single-use TTL token,
                                 persists it pending, pushes it to the phone
    wait(request_id)          -> blocks until the user taps, or TTL expires
    consume(request_id)       -> single-use guard; raises on replay/expiry

resolve(request_id, result) is called by the gateway (Telegram callback /
webhook) when the user taps Approve/Deny. The Event makes wait() return
immediately once resolved, so the orchestrator never busy-polls.

State machine: Pending -> Approved -> Consumed | Denied | Expired (TRD §8).
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from typing import Dict, Optional

from brain.approval.tokens import ApprovalToken, TokenError, TokenManager

log = logging.getLogger("rafa.approval")

APPROVED = "approved"
DENIED = "denied"
EXPIRED = "expired"


class ApprovalError(Exception):
    """Unknown request, double-resolve, or replay."""


@dataclass
class _Pending:
    token: ApprovalToken
    event: threading.Event
    result: Optional[str] = None


class ApprovalManager:
    def __init__(self, tokens: TokenManager, gateway, memory=None,
                 ttl_ms: int = 60_000):
        self._tokens = tokens
        self._gateway = gateway
        self._memory = memory
        self._ttl_ms = ttl_ms
        self._pending: Dict[str, _Pending] = {}
        self._lock = threading.Lock()

    def request(self, txn_id: str, summary: str) -> str:
        """Issue + persist + push a T3 approval. Returns its request_id."""
        token = self._tokens.issue(txn_id)
        rid = token.request_id
        with self._lock:
            self._pending[rid] = _Pending(token=token, event=threading.Event())
        if self._memory is not None:
            self._memory.record_approval(
                request_id=rid, txn_id=txn_id, summary=summary, ttl_ms=self._ttl_ms)
            self._memory.audit("approval_req", {"request_id": rid, "summary": summary})
        self._gateway.send(rid, summary, self._ttl_ms)
        return rid

    def resolve(self, request_id: str, result: str) -> None:
        """Record the user's tap. Called by the gateway. Idempotent-safe: a
        second resolve (replay of a tap) is rejected, not silently applied."""
        if result not in (APPROVED, DENIED):
            raise ApprovalError(f"invalid result {result!r}")
        with self._lock:
            pending = self._pending.get(request_id)
            if pending is None:
                raise ApprovalError(f"unknown request {request_id!r}")
            if pending.event.is_set():
                raise ApprovalError(f"request {request_id!r} already resolved")
            pending.result = result
            pending.event.set()
        if self._memory is not None:
            self._memory.update_approval_status(request_id, result)
            self._memory.audit("approval_res", {"request_id": request_id, "result": result})

    def wait(self, request_id: str, timeout_s: Optional[float] = None) -> str:
        """Block until resolved or TTL elapses. Returns approved|denied|expired."""
        with self._lock:
            pending = self._pending.get(request_id)
        if pending is None:
            raise ApprovalError(f"unknown request {request_id!r}")
        timeout = timeout_s if timeout_s is not None else self._ttl_ms / 1000.0
        if pending.event.wait(timeout) and pending.result is not None:
            return pending.result
        if self._memory is not None and pending.result is None:
            self._memory.update_approval_status(request_id, EXPIRED)
        return EXPIRED

    def consume(self, request_id: str) -> None:
        """Mark the approval used. Enforces single-use + unexpired via the signed
        token; raises ApprovalError on replay or expiry (the executor guard)."""
        with self._lock:
            pending = self._pending.get(request_id)
        if pending is None:
            raise ApprovalError(f"unknown request {request_id!r}")
        try:
            self._tokens.verify_and_consume(pending.token)
        except TokenError as exc:
            raise ApprovalError(str(exc)) from exc
        if self._memory is not None:
            self._memory.update_approval_status(request_id, "consumed")
