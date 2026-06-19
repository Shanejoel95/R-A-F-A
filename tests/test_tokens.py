"""Approval token tests (FR-8 / SEC-8): signed, single-use, TTL <= 60s."""

import time

import pytest

from brain.approval.tokens import ApprovalToken, TokenError, TokenManager

SECRET = b"test-signing-secret"


def test_issue_then_verify_succeeds_once():
    mgr = TokenManager(SECRET)
    tok = mgr.issue("txn-1")
    mgr.verify_and_consume(tok)  # first use OK


def test_replay_is_rejected():
    mgr = TokenManager(SECRET)
    tok = mgr.issue("txn-1")
    mgr.verify_and_consume(tok)
    with pytest.raises(TokenError):
        mgr.verify_and_consume(tok)  # second use rejected


def test_tampered_signature_rejected():
    mgr = TokenManager(SECRET)
    tok = mgr.issue("txn-1")
    forged = ApprovalToken(tok.request_id, tok.txn_id, tok.expires_at_ms, "deadbeef")
    with pytest.raises(TokenError):
        mgr.verify_and_consume(forged)


def test_tampered_txn_rejected():
    mgr = TokenManager(SECRET)
    tok = mgr.issue("txn-1")
    forged = ApprovalToken(tok.request_id, "txn-EVIL", tok.expires_at_ms, tok.signature)
    with pytest.raises(TokenError):
        mgr.verify_and_consume(forged)


def test_expired_token_rejected():
    mgr = TokenManager(SECRET, ttl_ms=1)
    tok = mgr.issue("txn-1")
    time.sleep(0.01)
    with pytest.raises(TokenError):
        mgr.verify_and_consume(tok)


def test_ttl_cannot_exceed_60s():
    with pytest.raises(ValueError):
        TokenManager(SECRET, ttl_ms=60_001)


def test_serialize_roundtrip():
    mgr = TokenManager(SECRET)
    tok = mgr.issue("txn-1")
    assert ApprovalToken.parse(tok.serialize()) == tok


def test_malformed_token_raises():
    with pytest.raises(TokenError):
        ApprovalToken.parse("not-a-valid-token")
