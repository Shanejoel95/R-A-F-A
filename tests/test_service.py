"""BrainService bus round-trip tests (Phase 2 wiring)."""

from brain.executor.system import ExecResult
from brain.orchestrator import Orchestrator
from brain.policy.engine import PolicyEngine
from brain.service import BrainService

from tests.conftest import FakeBeagle, FakeBus, FakeDispatcher, FakeResolver, FakeTTS

POLICY = PolicyEngine({"default_tier": "T3", "intents": {"query_info": "T0"}})


def _service(resolver, dispatcher, bus):
    orch = Orchestrator(resolver=resolver, policy=POLICY, dispatcher=dispatcher,
                        tts=FakeTTS(), beagle=FakeBeagle())
    return BrainService(bus, orch)


def test_utterance_in_response_out():
    resolver = FakeResolver({"intent": "query_info",
                             "plan": {"intent": "query_info"}, "confidence": 0.9})
    bus = FakeBus()
    svc = _service(resolver, FakeDispatcher(ExecResult(True, "Battery is at 80 percent.")), bus)
    svc.start()
    assert "up" in bus.status                      # publishes status on start (NFR-R4)

    bus.feed({"txn_id": "t-1", "device": "pc", "transcript": "what's my battery"})
    assert bus.responses == [
        {"txn_id": "t-1", "speak": "Battery is at 80 percent.", "status": "ok"}]


def test_empty_transcript_ignored():
    bus = FakeBus()
    svc = _service(FakeResolver({}), FakeDispatcher(ExecResult(True, "x")), bus)
    svc.start()
    bus.feed({"txn_id": "t-2", "device": "pc", "transcript": ""})
    assert bus.responses == []


def test_orchestrator_crash_reported_not_fatal():
    bus = FakeBus()
    # The orchestrator catches resolver errors itself, so force a harder failure
    # with a broken orchestrator to prove the service survives one bad utterance.
    class BrokenOrch:
        def process(self, transcript, device="pc"):
            raise RuntimeError("hard fail")

    svc = BrainService(bus, BrokenOrch())
    svc.start()
    bus.feed({"txn_id": "t-3", "device": "pc", "transcript": "hi"})
    assert bus.responses[0]["status"] == "error"
