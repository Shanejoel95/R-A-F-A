"""Approval-card summary tests (the MITM surface must be human-readable)."""

from brain.approval.summary import summarize


def test_send_email_is_specific():
    s = summarize({"intent": "send_email",
                   "slots": {"to": "client@acme.de", "subject": "Proposal"}})
    assert "client@acme.de" in s and "Proposal" in s


def test_run_shell_uses_command_field():
    s = summarize({"intent": "run_shell", "command": "rm -rf /tmp/x"})
    assert "rm -rf /tmp/x" in s


def test_unknown_intent_is_humanized_not_raw():
    s = summarize({"intent": "frobnicate_widget", "slots": {"id": 7}})
    assert "frobnicate widget" in s and "id=7" in s


def test_missing_slots_have_safe_placeholders():
    s = summarize({"intent": "send_email", "slots": {}})
    assert "?" in s  # no crash, shows a placeholder recipient
