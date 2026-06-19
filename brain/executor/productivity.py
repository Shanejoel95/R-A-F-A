"""Productivity executors (Phase 3): Notion / calendar / email.

Reads and drafts are low-tier; anything that *sends or posts externally* is T3
and only reaches here after a mobile approval (the orchestrator enforces that —
this module performs the action, it does not decide whether it's allowed).

Network SDKs are imported lazily and configured from secrets (brain.config),
so the module loads on a bare install. Methods return ExecResult.
"""

from __future__ import annotations

import logging

from brain.config import get_secret
from brain.executor.system import ExecResult

log = logging.getLogger("rafa.executor.productivity")


class ProductivityExecutor:
    # --- drafts (T2) -------------------------------------------------------

    def draft_email(self, to: str, subject: str, body: str) -> ExecResult:
        """Prepare an email without sending (T2). The send is a separate T3 step."""
        return ExecResult(True, f"Drafted an email to {to} with subject '{subject}'.",
                          detail=body[:500])

    # --- external sends (T3 — orchestrator already approved) ---------------

    def send_email(self, to: str, subject: str, body: str) -> ExecResult:
        api_key = get_secret("RESEND_API_KEY") or get_secret("SMTP_PASSWORD")
        if not api_key:
            return ExecResult(False, "Email isn't configured yet.",
                              detail="no RESEND_API_KEY/SMTP_PASSWORD")
        try:
            import requests
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError("requests not installed") from exc
        # Resend transactional API (swap for your provider).
        resp = requests.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {api_key}"},
            json={"from": get_secret("RAFA_FROM_EMAIL", "rafa@localhost"),
                  "to": [to], "subject": subject, "text": body},
            timeout=15)
        if resp.status_code >= 300:
            return ExecResult(False, "The email didn't send.", detail=resp.text[:300])
        return ExecResult(True, f"Sent the email to {to}.")

    def add_notion_task(self, title: str, database_id: str = "") -> ExecResult:
        token = get_secret("NOTION_TOKEN")
        db = database_id or get_secret("NOTION_TASKS_DB", "")
        if not token or not db:
            return ExecResult(False, "Notion isn't configured yet.",
                              detail="no NOTION_TOKEN/NOTION_TASKS_DB")
        try:
            import requests
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError("requests not installed") from exc
        resp = requests.post(
            "https://api.notion.com/v1/pages",
            headers={"Authorization": f"Bearer {token}",
                     "Notion-Version": "2022-06-28"},
            json={"parent": {"database_id": db},
                  "properties": {"Name": {"title": [{"text": {"content": title}}]}}},
            timeout=15)
        if resp.status_code >= 300:
            return ExecResult(False, "Couldn't add that to Notion.", detail=resp.text[:300])
        return ExecResult(True, f"Added '{title}' to Notion.")
