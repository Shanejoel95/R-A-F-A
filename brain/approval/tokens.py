"""Signed, single-use, short-TTL approval tokens (FR-8 / SEC-8).

A T3 action may only execute against a request_id that is (a) previously issued,
(b) unexpired (TTL <= 60s), and (c) not yet consumed. The HMAC signature makes
the token unforgeable; the consumed-set makes it single-use (replay-proof). In
production the consumed-set is the SQLite `approvals` table (TRD §6.1) — this
class keeps an in-memory set so the logic is unit-testable in isolation.

State machine (TRD §8): Pending -> Approved -> Consumed | Denied | Expired.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass

MAX_TTL_MS = 60_000  # FR-8: TTL must be <= 60s


class TokenError(Exception):
    """Raised when a token is invalid, expired, tampered, or already consumed."""


@dataclass(frozen=True)
class ApprovalToken:
    request_id: str
    txn_id: str
    expires_at_ms: int
    signature: str

    def serialize(self) -> str:
        return f"{self.request_id}.{self.txn_id}.{self.expires_at_ms}.{self.signature}"

    @classmethod
    def parse(cls, raw: str) -> "ApprovalToken":
        try:
            request_id, txn_id, exp, sig = raw.split(".")
            return cls(request_id, txn_id, int(exp), sig)
        except (ValueError, AttributeError) as exc:
            raise TokenError("malformed token") from exc


class TokenManager:
    def __init__(self, secret: bytes, ttl_ms: int = MAX_TTL_MS):
        if not secret:
            raise ValueError("signing secret required")
        if ttl_ms <= 0 or ttl_ms > MAX_TTL_MS:
            raise ValueError(f"ttl_ms must be in (0, {MAX_TTL_MS}]")
        self._secret = secret
        self._ttl_ms = ttl_ms
        self._consumed: set = set()

    def _now_ms(self) -> int:
        return int(time.time() * 1000)

    def _sign(self, request_id: str, txn_id: str, exp_ms: int) -> str:
        msg = f"{request_id}|{txn_id}|{exp_ms}".encode()
        return hmac.new(self._secret, msg, hashlib.sha256).hexdigest()

    def issue(self, txn_id: str) -> ApprovalToken:
        request_id = secrets.token_urlsafe(18)
        exp_ms = self._now_ms() + self._ttl_ms
        sig = self._sign(request_id, txn_id, exp_ms)
        return ApprovalToken(request_id, txn_id, exp_ms, sig)

    def verify_and_consume(self, token: ApprovalToken) -> None:
        """Validate signature, expiry, and single-use. Raises TokenError on any
        failure. On success the token is marked consumed and cannot be reused."""
        expected = self._sign(token.request_id, token.txn_id, token.expires_at_ms)
        if not hmac.compare_digest(expected, token.signature):
            raise TokenError("bad signature")
        if self._now_ms() > token.expires_at_ms:
            raise TokenError("expired")
        if token.request_id in self._consumed:
            raise TokenError("already consumed (replay)")
        self._consumed.add(token.request_id)
