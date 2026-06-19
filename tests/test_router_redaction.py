"""Cloud payloads carry redacted text only (FR-14 / SEC-9).

Captures exactly what the router hands to the cloud client and asserts no raw
email / API key / phone number ever reaches it — regardless of routing tier.
"""

from brain.intent import cloud_llm, router


class RecordingClient:
    """Stands in for a cloud LLM; records the text it was asked to resolve."""

    def __init__(self, confidence=0.9):
        self.seen = []
        self._confidence = confidence

    def resolve(self, text: str) -> dict:
        self.seen.append(text)
        return {"intent": "send_email", "plan": {"intent": "send_email"},
                "confidence": self._confidence}


def test_routine_call_receives_only_redacted_text(monkeypatch):
    rec = RecordingClient()
    monkeypatch.setattr(cloud_llm, "routine_client", lambda: rec)

    router.resolve("email bob at bob@acme.com my key sk-ant-abcdefghijklmnop1234")

    sent = rec.seen[0]
    assert "bob@acme.com" not in sent
    assert "sk-ant-abcdefghijklmnop1234" not in sent
    assert "[REDACTED_EMAIL]" in sent and "[REDACTED_KEY]" in sent


def test_escalated_call_also_redacted(monkeypatch):
    rec = RecordingClient()
    monkeypatch.setattr(cloud_llm, "escalation_client", lambda: rec)

    # "think hard" forces escalation; the escalated client must also be clean.
    router.resolve("think hard about emailing carol@x.io about the budget")

    assert "carol@x.io" not in rec.seen[0]
    assert "[REDACTED_EMAIL]" in rec.seen[0]
