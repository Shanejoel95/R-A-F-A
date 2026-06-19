"""ntfy gateway tests (Phase 4) — builds the right push without real network."""

import sys
import types

import pytest

from brain.approval.ntfy import NtfyGateway


def test_requires_topic_and_click_base():
    with pytest.raises(ValueError):
        NtfyGateway(topic_url="", click_base="https://x")


def test_send_posts_summary_with_approve_deny_actions(monkeypatch):
    captured = {}

    def fake_post(url, data=None, headers=None, timeout=None):
        captured["url"] = url
        captured["data"] = data
        captured["headers"] = headers
        return types.SimpleNamespace(status_code=200, text="ok")

    fake_requests = types.SimpleNamespace(post=fake_post)
    monkeypatch.setitem(sys.modules, "requests", fake_requests)

    gw = NtfyGateway(topic_url="https://ntfy.sh/rafa-xyz/",
                     click_base="http://10.99.0.1:8088/")
    gw.send("req-123", "Send email to client@acme.de", ttl_ms=60000)

    assert captured["url"] == "https://ntfy.sh/rafa-xyz"
    assert captured["data"] == "Send email to client@acme.de".encode()
    actions = captured["headers"]["Actions"]
    assert "Approve" in actions and "Deny" in actions
    assert "id=req-123" in actions               # request_id carried in callbacks
    assert "/approve?id=req-123" in actions and "/deny?id=req-123" in actions
