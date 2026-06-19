"""Phase 2 exit-gate: full T3 flow with REAL components (FR-7,8,13; SEC-8).

Wires the real ApprovalManager + SQLite MemoryStore + Orchestrator. A gateway
that auto-approves stands in for the phone tap, so the whole man-in-the-middle
path runs end to end: request -> approve -> execute once -> audit trail present.
"""

import threading

from brain.approval.manager import ApprovalManager, APPROVED
from brain.approval.tokens import TokenManager
from brain.executor.system import ExecResult
from brain.memory.store import MemoryStore
from brain.orchestrator import Orchestrator
from brain.policy.engine import PolicyEngine

from tests.conftest import FakeBeagle, FakeDispatcher, FakeResolver, FakeTTS

POLICY = PolicyEngine({"default_tier": "T3", "intents": {"send_email": "T3"}})


class AutoTapGateway:
    """Stands in for the phone: taps Approve as soon as the request arrives."""

    def __init__(self, result=APPROVED):
        self._result = result
        self.manager = None  # set after manager is built

    def send(self, request_id, summary, ttl_ms):
        # Resolve on a separate thread to mimic an async phone tap.
        threading.Thread(target=self.manager.resolve,
                         args=(request_id, self._result)).start()


def _build(tmp_path, gateway_result=APPROVED):
    store = MemoryStore(db_path=str(tmp_path / "rafa.db"))
    gateway = AutoTapGateway(gateway_result)
    approvals = ApprovalManager(TokenManager(b"sekret"), gateway, memory=store, ttl_ms=2000)
    gateway.manager = approvals
    resolver = FakeResolver({"intent": "send_email",
                             "plan": {"intent": "send_email",
                                      "slots": {"to": "client@acme.de", "subject": "Proposal"}},
                             "confidence": 0.95})
    orch = Orchestrator(resolver=resolver, policy=POLICY,
                        dispatcher=FakeDispatcher(ExecResult(True, "Sent.")),
                        tts=FakeTTS(), beagle=FakeBeagle(),
                        memory=store, approvals=approvals)
    return store, orch


def test_t3_end_to_end_approved_executes_and_audits(tmp_path):
    store, orch = _build(tmp_path)
    resp = orch.process("email the client the proposal", device="pc")

    assert resp.executed and resp.decision == "approved"

    # Transaction finalized (FR-13).
    row = store._conn.execute(
        "SELECT tier, decision FROM transactions").fetchone()
    assert row == ("T3", "approved")

    # Approval consumed (single-use, SEC-8).
    appr = store._conn.execute("SELECT status FROM approvals").fetchone()
    assert appr[0] == "consumed"

    # Audit trail holds the approval request + response events (OBS-1/2).
    events = [r[0] for r in store._conn.execute("SELECT event FROM audit_log").fetchall()]
    assert "approval_req" in events and "approval_res" in events


def test_t3_end_to_end_denied_aborts(tmp_path):
    store, orch = _build(tmp_path, gateway_result="denied")
    resp = orch.process("email the client", device="pc")
    assert resp.executed is False and resp.decision == "denied"
    appr = store._conn.execute("SELECT status FROM approvals").fetchone()
    assert appr[0] == "denied"
