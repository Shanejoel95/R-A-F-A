"""Approval manager tests — the T3 state machine (FR-7, FR-8, SEC-8)."""

import pytest

from brain.approval.gateway import LoggingGateway
from brain.approval.manager import ApprovalManager, ApprovalError, APPROVED, DENIED, EXPIRED
from brain.approval.tokens import TokenManager


def _mgr(ttl_ms=60_000):
    gateway = LoggingGateway()
    mgr = ApprovalManager(TokenManager(b"secret"), gateway, ttl_ms=ttl_ms)
    return mgr, gateway


def test_request_pushes_to_gateway():
    mgr, gateway = _mgr()
    rid = mgr.request("txn-1", "Send email to a@b.com")
    assert gateway.sent and gateway.sent[0][0] == rid


def test_approve_then_wait_returns_approved():
    mgr, _ = _mgr()
    rid = mgr.request("txn-1", "do it")
    mgr.resolve(rid, APPROVED)
    assert mgr.wait(rid) == APPROVED


def test_deny_returns_denied():
    mgr, _ = _mgr()
    rid = mgr.request("txn-1", "do it")
    mgr.resolve(rid, DENIED)
    assert mgr.wait(rid) == DENIED


def test_timeout_returns_expired():
    mgr, _ = _mgr()
    rid = mgr.request("txn-1", "do it")
    assert mgr.wait(rid, timeout_s=0.05) == EXPIRED   # never resolved


def test_consume_is_single_use_replay_rejected():
    mgr, _ = _mgr()
    rid = mgr.request("txn-1", "do it")
    mgr.resolve(rid, APPROVED)
    mgr.wait(rid)
    mgr.consume(rid)                      # first use OK
    with pytest.raises(ApprovalError):
        mgr.consume(rid)                  # replay rejected (SEC-8)


def test_double_resolve_rejected():
    mgr, _ = _mgr()
    rid = mgr.request("txn-1", "do it")
    mgr.resolve(rid, APPROVED)
    with pytest.raises(ApprovalError):
        mgr.resolve(rid, DENIED)


def test_unknown_request_rejected():
    mgr, _ = _mgr()
    with pytest.raises(ApprovalError):
        mgr.resolve("nope", APPROVED)


def test_invalid_result_rejected():
    mgr, _ = _mgr()
    rid = mgr.request("txn-1", "do it")
    with pytest.raises(ApprovalError):
        mgr.resolve(rid, "maybe")
