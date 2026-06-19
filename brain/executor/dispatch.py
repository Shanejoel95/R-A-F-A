"""Action dispatch (Phase 1).

Maps a resolved plan (intent + slots) to an executor handler and returns an
ExecResult. Only the T0/T1 starter set is wired in P1; the policy engine gates
which plans ever reach here (the orchestrator only dispatches T0/T1).

Handlers are injectable so the dispatch logic is unit-testable without touching
real system state.
"""

from __future__ import annotations

import logging
from typing import Callable, Dict, Optional

from brain.executor import system
from brain.executor.system import ExecResult

log = logging.getLogger("rafa.executor")

Handler = Callable[[dict], ExecResult]


def _query_info(plan: dict) -> ExecResult:
    """T0 read-only lookups. Topic-routed; general Q&A is a later phase."""
    topic = str(plan.get("slots", {}).get("topic", "")).lower()
    if topic in ("battery", "charge", "power"):
        return system.battery()
    if topic in ("time", "clock"):
        return system.current_time()
    return ExecResult(False, "I can't answer that one yet.")


def _set_volume(plan: dict) -> ExecResult:
    slots = plan.get("slots", {})
    level = slots.get("level", slots.get("value"))
    if level is None:
        return ExecResult(False, "What volume would you like?")
    try:
        return system.set_volume(int(level))
    except (TypeError, ValueError):
        return ExecResult(False, "I didn't catch the volume level.")


def _open_app(plan: dict) -> ExecResult:
    name = plan.get("slots", {}).get("name") or plan.get("slots", {}).get("app")
    if not name:
        return ExecResult(False, "Which app should I open?")
    return system.open_app(str(name))


def _start_timer(plan: dict) -> ExecResult:
    minutes = plan.get("slots", {}).get("minutes")
    if minutes is None:
        return ExecResult(False, "How long should the timer be?")
    # TODO(P1): schedule a threading.Timer that fires a TTS reply when done.
    return ExecResult(True, f"Timer set for {minutes} minutes.")


def _play_music(plan: dict) -> ExecResult:
    # TODO(P3): wire to a media controller.
    return ExecResult(True, "Playing music.")


DEFAULT_HANDLERS: Dict[str, Handler] = {
    "query_info": _query_info,
    "set_volume": _set_volume,
    "open_app": _open_app,
    "start_timer": _start_timer,
    "play_music": _play_music,
}


def build_dispatcher(shell_allowlist=None):
    """Wire the full Phase 3 executor set (browser, productivity, smart home,
    shell). Executors construct without network/secrets (calls fail gracefully
    if unconfigured), so this is safe to build at startup on any host."""
    from brain.executor.browser import BrowserExecutor
    from brain.executor.productivity import ProductivityExecutor
    from brain.executor.shell import ShellExecutor
    from brain.executor.smarthome import SmartHomeExecutor

    browser = BrowserExecutor()
    prod = ProductivityExecutor()
    home = SmartHomeExecutor()

    def _summarize_page(plan):
        url = plan.get("slots", {}).get("url", "")
        return browser.summarize_page(url) if url else ExecResult(False, "Which page?")

    def _add_notion_task(plan):
        title = plan.get("slots", {}).get("title", "")
        return prod.add_notion_task(title) if title else ExecResult(False, "Task title?")

    def _draft_email(plan):
        s = plan.get("slots", {})
        return prod.draft_email(s.get("to", ""), s.get("subject", ""), s.get("body", ""))

    def _send_email(plan):
        s = plan.get("slots", {})
        return prod.send_email(s.get("to", ""), s.get("subject", ""), s.get("body", ""))

    def _smart_home(plan):
        s = plan.get("slots", {})
        return home.call_service(s.get("domain", "homeassistant"),
                                 s.get("service", "turn_off"), s.get("entity_id", ""))

    handlers = dict(DEFAULT_HANDLERS)
    handlers.update({
        "summarize_page": _summarize_page,
        "add_notion_task": _add_notion_task,
        "draft_email": _draft_email,
        "send_email": _send_email,
        "smart_home_control": _smart_home,
    })
    shell = ShellExecutor(shell_allowlist or []) if shell_allowlist is not None else None
    return Dispatcher(handlers=handlers, shell=shell)


class Dispatcher:
    def __init__(self, handlers: Optional[Dict[str, Handler]] = None, shell=None):
        self._handlers = dict(handlers if handlers is not None else DEFAULT_HANDLERS)
        # A ShellExecutor (brain.executor.shell) enables run_shell with its own
        # allowlist re-check (FR-15). Omit it and run_shell is simply unhandled.
        if shell is not None:
            self._handlers.setdefault("run_shell", self._make_shell_handler(shell))

    @staticmethod
    def _make_shell_handler(shell) -> Handler:
        def _run_shell(plan: dict) -> ExecResult:
            command = plan.get("command") or plan.get("slots", {}).get("command", "")
            return shell.run(command)
        return _run_shell

    def dispatch(self, plan: dict) -> ExecResult:
        intent = plan.get("intent")
        handler = self._handlers.get(intent)
        if handler is None:
            log.warning("no handler for intent %r", intent)
            return ExecResult(False, "I don't know how to do that yet.")
        try:
            return handler(plan)
        except Exception as exc:  # executor must never crash the Brain
            log.exception("handler for %r failed", intent)
            return ExecResult(False, "Something went wrong running that.", str(exc))
