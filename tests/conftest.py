"""Shared test fakes for the Phase 1 orchestrator flow."""

from dataclasses import dataclass, field
from typing import List

from brain.executor.system import ExecResult


@dataclass
class FakeRoute:
    result: dict
    route: str = "routine"
    redactions: list = field(default_factory=list)


class FakeResolver:
    """Returns a canned intent result; records the text it was given."""

    def __init__(self, result: dict, route: str = "routine", redactions=None):
        self._route = FakeRoute(result, route, redactions or [])
        self.seen: List[str] = []

    def resolve(self, text: str) -> FakeRoute:
        self.seen.append(text)
        return self._route


class FakeDispatcher:
    def __init__(self, exec_result: ExecResult):
        self._result = exec_result
        self.dispatched: list = []

    def dispatch(self, plan: dict) -> ExecResult:
        self.dispatched.append(plan)
        return self._result


class FakeTTS:
    def __init__(self):
        self.spoken: List[str] = []

    def speak(self, text: str, on_amplitude=None) -> None:
        self.spoken.append(text)


class FakeBeagle:
    def __init__(self):
        self.states: list = []

    def set(self, state, amplitude: float = 0.0) -> None:
        self.states.append(state)


class FakeConfirmer:
    """T2 same-device confirm fake: answers `yes` (bool) regardless of prompt."""

    def __init__(self, yes: bool):
        self._yes = yes
        self.asked: List[str] = []

    def confirm(self, summary: str) -> bool:
        self.asked.append(summary)
        return self._yes


class FakeApprovals:
    """T3 ApprovalManager fake: resolves to a fixed result; tracks consume()."""

    def __init__(self, result: str):
        self._result = result          # 'approved' | 'denied' | 'expired'
        self.requested: list = []
        self.consumed: list = []

    def request(self, txn_id: str, summary: str) -> str:
        rid = f"req-{len(self.requested)}"
        self.requested.append((txn_id, summary, rid))
        return rid

    def wait(self, request_id: str, timeout_s=None) -> str:
        return self._result

    def consume(self, request_id: str) -> None:
        self.consumed.append(request_id)


class FakeBus:
    """Bus fake with the MqttBus surface BrainService depends on."""

    def __init__(self):
        self.responses: list = []
        self.status: list = []
        self._handler = None

    def start(self, on_utterance) -> None:
        self._handler = on_utterance
        self.status.append("up")

    def stop(self) -> None:
        self.status.append("down")

    def publish_response(self, txn_id, speak, display="", status="ok") -> None:
        self.responses.append({"txn_id": txn_id, "speak": speak, "status": status})

    def feed(self, payload: dict) -> None:
        """Simulate an inbound utterance from a client."""
        assert self._handler is not None, "start() not called"
        self._handler(payload)
