"""Phase 3 dispatcher wiring: new intents routed; run_shell re-checks allowlist."""

from brain.executor.dispatch import build_dispatcher


def test_run_shell_blocked_at_dispatch_layer():
    disp = build_dispatcher(shell_allowlist=["ls"])
    res = disp.dispatch({"intent": "run_shell", "command": "rm -rf /"})
    assert res.ok is False and "allowlist" in res.speak.lower()


def test_run_shell_allowlisted_runs():
    disp = build_dispatcher(shell_allowlist=["echo ok"])
    res = disp.dispatch({"intent": "run_shell", "command": "echo ok"})
    assert res.ok and "ok" in res.detail


def test_unconfigured_productivity_fails_gracefully():
    disp = build_dispatcher(shell_allowlist=[])
    # No NOTION_TOKEN in the test env -> graceful failure, not a crash.
    res = disp.dispatch({"intent": "add_notion_task", "slots": {"title": "Buy milk"}})
    assert res.ok is False and "notion" in res.speak.lower()


def test_unknown_intent_still_handled_safely():
    disp = build_dispatcher(shell_allowlist=[])
    assert disp.dispatch({"intent": "nonexistent"}).ok is False
