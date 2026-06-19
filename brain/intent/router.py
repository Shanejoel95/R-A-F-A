"""Tiered intent routing (RAFA-Implementation-Plan §0, Phase 3).

Cheapest-capable-first: route routine commands to Haiku/Kimi, escalate to Opus
only on low confidence or an explicit "think hard". Redaction runs before any
call; a per-turn spend guard (SEC-10) is enforced by the caller via SpendGuard.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from brain.intent import cloud_llm
from brain.intent.redact import redact

LOW_CONFIDENCE = 0.55
_THINK_HARD_HINTS = ("think hard", "think carefully", "reason through", "deep dive")


@dataclass
class RouteResult:
    result: dict
    route: str  # "routine" | "escalation"
    redactions: list = field(default_factory=list)  # [(category, original)]


def _wants_escalation(transcript: str) -> bool:
    low = transcript.lower()
    return any(h in low for h in _THINK_HARD_HINTS)


def resolve(transcript: str, redaction_categories=None) -> RouteResult:
    """Resolve an intent, escalating when the routine tier is unsure.

    Note: the transcript is redacted here so nothing un-redacted ever reaches a
    provider, regardless of which tier handles it.
    """
    red = redact(transcript, redaction_categories)
    clean = red.text

    if _wants_escalation(transcript):
        out = cloud_llm.escalation_client().resolve(clean)
        return RouteResult(out, "escalation", red.redactions)

    routine = cloud_llm.routine_client().resolve(clean)
    if float(routine.get("confidence", 0.0)) < LOW_CONFIDENCE:
        escalated = cloud_llm.escalation_client().resolve(clean)
        return RouteResult(escalated, "escalation", red.redactions)
    return RouteResult(routine, "routine", red.redactions)
