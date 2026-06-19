"""Executor dispatch tests (Phase 1)."""

from brain.executor.dispatch import Dispatcher
from brain.executor.system import ExecResult


def test_dispatch_routes_to_handler():
    calls = []

    def handler(plan):
        calls.append(plan)
        return ExecResult(True, "done")

    d = Dispatcher(handlers={"open_app": handler})
    res = d.dispatch({"intent": "open_app", "slots": {"name": "VS Code"}})
    assert res.ok and res.speak == "done"
    assert calls and calls[0]["slots"]["name"] == "VS Code"


def test_unknown_intent_returns_graceful_failure():
    d = Dispatcher(handlers={})
    res = d.dispatch({"intent": "nope"})
    assert res.ok is False


def test_handler_exception_is_contained():
    def boom(plan):
        raise RuntimeError("kaboom")

    d = Dispatcher(handlers={"open_app": boom})
    res = d.dispatch({"intent": "open_app"})
    assert res.ok is False  # executor never crashes the Brain


def test_set_volume_missing_level_asks():
    from brain.executor import dispatch as dmod
    d = Dispatcher(handlers={"set_volume": dmod._set_volume})
    res = d.dispatch({"intent": "set_volume", "slots": {}})
    assert res.ok is False


def test_start_timer_acknowledges():
    from brain.executor import dispatch as dmod
    d = Dispatcher(handlers={"start_timer": dmod._start_timer})
    res = d.dispatch({"intent": "start_timer", "slots": {"minutes": 25}})
    assert res.ok and "25" in res.speak
