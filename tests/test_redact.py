"""Redaction tests (FR-14 / SEC-9)."""

from brain.intent.redact import redact


def test_redacts_email():
    r = redact("email the proposal to client@acme.de please")
    assert "client@acme.de" not in r.text
    assert "[REDACTED_EMAIL]" in r.text
    assert r.changed


def test_redacts_phone():
    r = redact("call me at +49 151 23456789 tomorrow")
    assert "23456789" not in r.text
    assert "[REDACTED_PHONE]" in r.text


def test_redacts_api_key():
    r = redact("my key is sk-ant-api03-ABCDEFGHIJKLMNOPQRSTUVWX12345")
    assert "sk-ant-api03" not in r.text
    assert "[REDACTED_KEY]" in r.text


def test_clean_text_unchanged():
    r = redact("what is my battery level")
    assert r.text == "what is my battery level"
    assert not r.changed


def test_category_filter_only_redacts_requested():
    r = redact("mail client@acme.de", categories=["phone_numbers"])
    assert "client@acme.de" in r.text  # email not in requested categories
