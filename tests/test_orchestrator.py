"""Orchestrator flow + tier-invariant tests (Phase 1; FR-3/4/5/10)."""

from brain.beagle import BeagleState
from brain.executor.system import ExecResult
from brain.orchestrator import Orchestrator
from brain.policy.engine import PolicyEngine
from brain.intent.spend import SpendGuard

from tests.conftest import (FakeApprovals, FakeBeagle, FakeConfirmer,
                            FakeDispatcher, FakeResolver, FakeTTS)

POLICY = PolicyEngine({
    "default_tier": "T3",
    "intents": {
        "query_info": "T0",
        "set_volume": "T1",
        "send_email": "T3",
        "move_money": "T4",
        "run_shell": "T3",
    },
    "shell_allowlist": ["ls"],
})


def _orch(resolver, dispatcher, **kw):
    return Orchestrator(
        resolver=resolver, policy=POLICY, dispatcher=dispatcher,
        tts=kw.get("tts", FakeTTS()), beagle=kw.get("beagle", FakeBeagle()),
        spend=kw.get("spend"), confirmer=kw.get("confirmer"),
        approvals=kw.get("approvals"),
    )


def test_t0_executes_and_speaks_result():
    resolver = FakeResolver({"intent": "query_info",
                             "plan": {"intent": "query_info", "slots": {"topic": "battery"}},
                             "confidence": 0.95})
    dispatcher = FakeDispatcher(ExecResult(True, "Battery is at 80 percent."))
    tts, beagle = FakeTTS(), FakeBeagle()
    resp = _orch(resolver, dispatcher, tts=tts, beagle=beagle).process("rafa what's my battery")

    assert resp.executed is True
    assert resp.tier == "T0"
    assert tts.spoken == ["Battery is at 80 percent."]
    assert dispatcher.dispatched  # the plan reached the executor


def test_beagle_state_sequence_on_success():
    resolver = FakeResolver({"intent": "query_info",
                             "plan": {"intent": "query_info", "slots": {"topic": "battery"}},
                             "confidence": 0.9})
    beagle = FakeBeagle()
    _orch(resolver, FakeDispatcher(ExecResult(True, "ok")), beagle=beagle).process("x")
    assert beagle.states == [
        BeagleState.THINKING, BeagleState.SPEAKING,
        BeagleState.SUCCESS, BeagleState.SLEEPING,
    ]


def test_t1_executes():
    resolver = FakeResolver({"intent": "set_volume",
                             "plan": {"intent": "set_volume", "slots": {"level": 30}},
                             "confidence": 0.9})
    dispatcher = FakeDispatcher(ExecResult(True, "Volume set to 30 percent."))
    resp = _orch(resolver, dispatcher).process("set volume to 30")
    assert resp.executed and resp.tier == "T1"


def test_t3_is_not_executed_in_p1():
    resolver = FakeResolver({"intent": "send_email",
                             "plan": {"intent": "send_email"}, "confidence": 0.9})
    dispatcher = FakeDispatcher(ExecResult(True, "should not run"))
    beagle = FakeBeagle()
    resp = _orch(resolver, dispatcher, beagle=beagle).process("email the client")

    assert resp.executed is False
    assert resp.tier == "T3"
    assert dispatcher.dispatched == []          # invariant: never reached executor
    assert BeagleState.DENIED in beagle.states


def test_t4_never_executes():
    resolver = FakeResolver({"intent": "move_money",
                             "plan": {"intent": "move_money"}, "confidence": 0.9})
    dispatcher = FakeDispatcher(ExecResult(True, "nope"))
    resp = _orch(resolver, dispatcher).process("move money")
    assert resp.executed is False
    assert resp.decision == "assist_only"
    assert dispatcher.dispatched == []


def test_unknown_intent_defaults_to_t3_and_is_refused():
    resolver = FakeResolver({"intent": "frobnicate",
                             "plan": {"intent": "frobnicate"}, "confidence": 0.9})
    dispatcher = FakeDispatcher(ExecResult(True, "nope"))
    resp = _orch(resolver, dispatcher).process("frobnicate the widget")
    assert resp.tier == "T3" and resp.executed is False
    assert dispatcher.dispatched == []


def test_non_allowlisted_shell_denied():
    resolver = FakeResolver({"intent": "run_shell",
                             "plan": {"intent": "run_shell", "command": "rm -rf /"},
                             "confidence": 0.9})
    dispatcher = FakeDispatcher(ExecResult(True, "nope"))
    resp = _orch(resolver, dispatcher).process("delete everything")
    assert resp.decision == "denied"
    assert dispatcher.dispatched == []


class _BoomResolver:
    def resolve(self, text):
        raise RuntimeError("provider down")


def test_provider_failure_is_reported_not_crashed():
    dispatcher = FakeDispatcher(ExecResult(True, "nope"))
    resp = _orch(_BoomResolver(), dispatcher).process("what's my battery")
    assert resp.decision == "error"
    assert resp.executed is False
    assert dispatcher.dispatched == []  # default-deny: nothing runs on failure


def test_spend_cap_blocks_before_resolving():
    resolver = FakeResolver({"intent": "query_info",
                             "plan": {"intent": "query_info"}, "confidence": 0.9})
    spent = SpendGuard(daily_cap_tokens=0)  # no budget
    resp = _orch(resolver, FakeDispatcher(ExecResult(True, "x")), spend=spent).process("hi")
    assert resp.decision == "capped"
    assert resolver.seen == []  # never called the cloud


# --- Phase 2: T2 same-device confirm (FR-6) -------------------------------

def _t2_resolver():
    return FakeResolver({"intent": "create_event",
                         "plan": {"intent": "create_event",
                                  "slots": {"title": "Dentist", "time": "3pm"}},
                         "confidence": 0.9})


def _t2_policy_orch(resolver, dispatcher, **kw):
    policy = PolicyEngine({"default_tier": "T3", "intents": {"create_event": "T2"}})
    return Orchestrator(resolver=resolver, policy=policy, dispatcher=dispatcher,
                        tts=kw.get("tts", FakeTTS()), beagle=kw.get("beagle", FakeBeagle()),
                        confirmer=kw.get("confirmer"))


def test_t2_yes_executes():
    dispatcher = FakeDispatcher(ExecResult(True, "Event created."))
    resp = _t2_policy_orch(_t2_resolver(), dispatcher,
                           confirmer=FakeConfirmer(yes=True)).process("add dentist at 3")
    assert resp.executed and resp.decision == "confirmed"
    assert dispatcher.dispatched


def test_t2_no_aborts():
    dispatcher = FakeDispatcher(ExecResult(True, "should not run"))
    resp = _t2_policy_orch(_t2_resolver(), dispatcher,
                           confirmer=FakeConfirmer(yes=False)).process("add dentist at 3")
    assert resp.executed is False and resp.decision == "aborted"
    assert dispatcher.dispatched == []   # invariant: no execution without confirm


# --- Phase 2: T3 mobile approval (FR-7, FR-8) -----------------------------

def _t3_resolver():
    return FakeResolver({"intent": "send_email",
                         "plan": {"intent": "send_email",
                                  "slots": {"to": "client@acme.de", "subject": "Proposal"}},
                         "confidence": 0.9})


def test_t3_approved_executes_once_and_consumes():
    dispatcher = FakeDispatcher(ExecResult(True, "Sent."))
    approvals = FakeApprovals("approved")
    beagle = FakeBeagle()
    resp = _orch(_t3_resolver(), dispatcher, approvals=approvals,
                 beagle=beagle).process("email the client the proposal")
    assert resp.executed and resp.decision == "approved"
    assert dispatcher.dispatched           # reached executor only after approval
    assert approvals.consumed == ["req-0"]  # single-use consume (SEC-8)
    assert BeagleState.AWAITING_APPROVAL in beagle.states


def test_t3_denied_aborts_and_never_executes():
    dispatcher = FakeDispatcher(ExecResult(True, "should not run"))
    approvals = FakeApprovals("denied")
    resp = _orch(_t3_resolver(), dispatcher, approvals=approvals).process("email the client")
    assert resp.executed is False and resp.decision == "denied"
    assert dispatcher.dispatched == []
    assert approvals.consumed == []         # nothing consumed on deny


def test_t3_expired_aborts():
    dispatcher = FakeDispatcher(ExecResult(True, "should not run"))
    approvals = FakeApprovals("expired")
    resp = _orch(_t3_resolver(), dispatcher, approvals=approvals).process("email the client")
    assert resp.executed is False and resp.decision == "aborted"
    assert dispatcher.dispatched == []


def test_t3_without_approvals_defers_and_never_executes():
    dispatcher = FakeDispatcher(ExecResult(True, "should not run"))
    resp = _orch(_t3_resolver(), dispatcher).process("email the client")  # no approvals
    assert resp.executed is False
    assert dispatcher.dispatched == []
