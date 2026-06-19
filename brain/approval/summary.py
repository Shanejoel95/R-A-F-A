"""Plain-language action summaries for approval cards (PRD §6, FR-8 context).

The user must approve the *action*, not a vague label: an approval card reads
"Send email to client@acme.de with subject 'Proposal'", never "send_email".
This module turns a plan into that one-line summary. Same text is spoken for
the T2 same-device confirm.
"""

from __future__ import annotations


def _g(slots: dict, *keys: str, default: str = "?") -> str:
    for k in keys:
        v = slots.get(k)
        if v:
            return str(v)
    return default


def summarize(plan: dict) -> str:
    intent = plan.get("intent") or "action"
    slots = plan.get("slots") or {}

    if intent == "send_email":
        return (f"Send email to {_g(slots, 'to', 'recipient')} "
                f"with subject '{_g(slots, 'subject', default='(no subject)')}'")
    if intent == "send_dm":
        return f"Send a message to {_g(slots, 'to', 'recipient', 'channel')}: " \
               f"'{_g(slots, 'text', 'message', default='')}'"
    if intent == "delete_files":
        return f"Delete {_g(slots, 'path', 'file', 'target')}"
    if intent == "run_shell":
        return f"Run shell command: {plan.get('command') or _g(slots, 'command')}"
    if intent == "create_event":
        return (f"Create calendar event '{_g(slots, 'title', 'name')}' "
                f"at {_g(slots, 'time', 'when', 'start')}")
    if intent == "draft_message":
        return f"Draft a message to {_g(slots, 'to', 'recipient')}"
    if intent == "unlock_smart_lock":
        return f"Unlock {_g(slots, 'lock', 'door', default='the smart lock')}"

    # Fallback: humanize the intent and append any slots.
    label = intent.replace("_", " ")
    if slots:
        detail = ", ".join(f"{k}={v}" for k, v in slots.items())
        return f"{label} ({detail})"
    return label
