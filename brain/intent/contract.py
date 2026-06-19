"""Structured intent contract (FR-3).

The cloud LLM must return strict JSON matching this schema (via structured
outputs). Validating with Pydantic stops free-text drift and makes intent
resolution unit-testable against golden fixtures.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

try:
    from pydantic import BaseModel, Field
except ImportError:  # pragma: no cover - pydantic is a P1 dependency
    BaseModel = object  # type: ignore

    def Field(*args, **kwargs):  # type: ignore
        return None


class Plan(BaseModel):  # type: ignore[misc]
    """The concrete action RAFA would take."""

    intent: str = Field(..., description="Mapped intent key, e.g. 'set_volume'")
    slots: Dict[str, Any] = Field(default_factory=dict, description="Extracted args")
    command: Optional[str] = Field(default=None, description="Shell command, if run_shell")


class IntentResult(BaseModel):  # type: ignore[misc]
    intent: str
    slots: Dict[str, Any] = Field(default_factory=dict)
    plan: Plan
    confidence: float = Field(..., ge=0.0, le=1.0)
    route: str = Field(default="routine", description="'routine' | 'escalation'")


# Canonical intent vocabulary — MUST stay in sync with policy/tiers.yaml. The
# resolver must map to exactly one of these (or "unknown" -> default-deny T3).
ALLOWED_INTENTS = [
    "query_info", "read_calendar", "start_timer", "open_app", "set_volume",
    "play_music", "create_event", "draft_message", "send_email", "send_dm",
    "delete_files", "run_shell", "unlock_smart_lock", "change_password",
    "move_money", "unknown",
]

# Slot hints per intent, surfaced to the model so it fills the right fields.
SLOT_HINTS = {
    "query_info": "slots.topic in ['battery','time']",
    "set_volume": "slots.level int 0-100",
    "open_app": "slots.name = application name",
    "start_timer": "slots.minutes int",
    "run_shell": "plan.command = exact shell command",
}

# JSON schema handed to the model's structured-outputs `output_config.format`.
INTENT_JSON_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "intent": {"type": "string", "enum": ALLOWED_INTENTS},
        "slots": {"type": "object", "additionalProperties": True},
        "plan": {
            "type": "object",
            "properties": {
                "intent": {"type": "string", "enum": ALLOWED_INTENTS},
                "slots": {"type": "object", "additionalProperties": True},
                "command": {"type": ["string", "null"]},
            },
            "required": ["intent"],
            "additionalProperties": False,
        },
        "confidence": {"type": "number"},
    },
    "required": ["intent", "plan", "confidence"],
    "additionalProperties": False,
}
