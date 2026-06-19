"""Transcript redaction (FR-14 / SEC-9).

Runs BEFORE any cloud LLM call. With the API-brain decision (see
RAFA-Implementation-Plan §0), cloud is the default path, so redaction runs on
every command — emails, API keys, and phone numbers are stripped from the text
before it leaves the device. Audio never leaves the device at all (G-2).

Stdlib-only (re) so it's trivially testable and has no import cost.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
# Phone: international or grouped; deliberately conservative to avoid eating
# ordinary numbers, but catches 7+ digit runs with separators or a leading +.
_PHONE = re.compile(
    r"(?<!\w)(\+?\d[\d\s().-]{6,}\d)(?!\w)"
)
# API-key-ish tokens: long high-entropy strings, common provider prefixes.
_API_KEY = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{16,}"
    r"|sk-ant-[A-Za-z0-9_-]{16,}"
    r"|AKIA[0-9A-Z]{16}"
    r"|gh[pousr]_[A-Za-z0-9]{20,}"
    r"|[A-Za-z0-9_-]{32,})\b"
)

_REPLACEMENTS = [
    ("email_addresses", _EMAIL, "[REDACTED_EMAIL]"),
    ("api_keys", _API_KEY, "[REDACTED_KEY]"),
    ("phone_numbers", _PHONE, "[REDACTED_PHONE]"),
]


@dataclass
class RedactionResult:
    text: str
    redactions: list = field(default_factory=list)  # list[(category, original)]

    @property
    def changed(self) -> bool:
        return bool(self.redactions)


def redact(text: str, categories: list | None = None) -> RedactionResult:
    """Redact configured categories from text.

    categories defaults to all; pass the `redaction` list from tiers.yaml to
    honor the policy file exactly.
    """
    enabled = set(categories) if categories is not None else {c for c, _, _ in _REPLACEMENTS}
    found: list = []
    out = text
    # API keys first so they aren't partially eaten by the phone matcher.
    for category, pattern, token in sorted(
        _REPLACEMENTS, key=lambda r: 0 if r[0] == "api_keys" else 1
    ):
        if category not in enabled:
            continue

        def _sub(m: "re.Match") -> str:
            found.append((category, m.group(0)))
            return token

        out = pattern.sub(_sub, out)
    return RedactionResult(text=out, redactions=found)
