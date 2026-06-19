"""Orchestrator — wake-result -> reply (Phase 1).

Takes a transcript (the desktop client produces it locally from wake+STT; in P1
that's in-process) and runs: spend check -> intent resolve (cloud, redacted) ->
policy classify -> execute (T0/T1 only) or refuse -> TTS -> audit. Drives the
beagle through THINKING -> SPEAKING -> SUCCESS/DENIED -> SLEEPING.

Components are injected so the whole flow is unit-testable with fakes. The tier
invariant (TRD §7.3) is enforced here: only T0/T1 plans ever reach the
dispatcher; T2 needs same-device confirm (P2), T3 needs mobile approval (P2),
T4 is never executed, DENY is refused.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Optional

from brain.approval.manager import APPROVED, DENIED
from brain.approval.summary import summarize as _default_summarize
from brain.beagle import BeagleState
from brain.policy.engine import Decision

log = logging.getLogger("rafa.orchestrator")

_AUTO_TIERS = {"T0", "T1"}


@dataclass
class Response:
    speak: str
    tier: str
    route: str
    executed: bool
    decision: str  # 'auto'|'deferred'|'assist_only'|'denied'|'capped'
    redactions: list = field(default_factory=list)


class Orchestrator:
    def __init__(self, resolver, policy, dispatcher, tts, beagle,
                 memory=None, spend=None, confirmer=None, approvals=None,
                 summarize=None, device_default: str = "pc"):
        self.resolver = resolver        # .resolve(text) -> RouteResult-like
        self.policy = policy            # .classify(plan) -> Decision
        self.dispatcher = dispatcher    # .dispatch(plan) -> ExecResult
        self.tts = tts                  # .speak(text)
        self.beagle = beagle            # .set(BeagleState)
        self.memory = memory            # optional MemoryStore
        self.spend = spend              # optional SpendGuard
        self.confirmer = confirmer      # optional T2 same-device confirm: .confirm(summary)->bool
        self.approvals = approvals      # optional T3 ApprovalManager
        self._summarize = summarize or _default_summarize
        self.device_default = device_default

    def process(self, transcript: str, device: Optional[str] = None) -> Response:
        device = device or self.device_default
        self.beagle.set(BeagleState.THINKING)

        # Spend cap (SEC-10): refuse before any cloud call once the cap is hit.
        if self.spend is not None and not self.spend.allow():
            return self._refuse(
                transcript, device,
                "I've reached today's usage limit. Try again later.",
                tier="DENY", route="none", decision="capped",
            )

        try:
            outcome = self.resolver.resolve(transcript)
        except Exception as exc:  # provider/network failure — report, stay up, deny
            log.warning("intent resolver failed: %s", exc)
            msg = "I couldn't reach my brain just now. Try again in a moment."
            self.beagle.set(BeagleState.SPEAKING)
            self.tts.speak(msg)
            self.beagle.set(BeagleState.ERROR)
            self.beagle.set(BeagleState.SLEEPING)
            if self.memory is not None:
                self.memory.record_transaction(
                    device=device, transcript=transcript, tier="ERROR",
                    decision="error", result={"error": str(exc)},
                )
            return Response(speak=msg, tier="ERROR", route="none",
                            executed=False, decision="error")

        result = getattr(outcome, "result", outcome) or {}
        route = getattr(outcome, "route", "routine")
        redactions = getattr(outcome, "redactions", [])
        if self.spend is not None:
            # Rough fallback until clients surface real usage; ~4 chars/token.
            self.spend.record(max(1, len(transcript) // 4))

        plan = result.get("plan") or {"intent": result.get("intent")}
        decision: Decision = self.policy.classify(plan)

        if decision.tier in _AUTO_TIERS:
            exec_result = self.dispatcher.dispatch(plan)
            self._reply(exec_result.speak, success=exec_result.ok)
            return self._record(transcript, device, plan, decision, route, redactions,
                                speak=exec_result.speak,
                                executed=exec_result.ok, decision_label="auto")

        if decision.tier == "T2":
            return self._handle_t2(transcript, device, plan, decision, route, redactions)

        if decision.tier == "T3":
            return self._handle_t3(transcript, device, plan, decision, route, redactions)

        if decision.tier == "T4":
            msg = "I can't do that automatically. I'll guide you through it instead."
            self._reply(msg, success=False)
            return self._record(transcript, device, plan, decision, route, redactions,
                                speak=msg, executed=False, decision_label="assist_only")

        # DENY (e.g. non-allowlisted shell)
        msg = "I'm not allowed to do that."
        self._reply(msg, success=False)
        return self._record(transcript, device, plan, decision, route, redactions,
                            speak=msg, executed=False, decision_label="denied")

    # --- T2 same-device confirm (FR-6) -------------------------------------

    def _handle_t2(self, transcript, device, plan, decision, route, redactions) -> Response:
        if self.confirmer is None:
            msg = "That needs a quick confirmation, which isn't set up here."
            return self._deferred(transcript, device, plan, decision, route, redactions, msg)

        summary = self._summarize(plan)
        self.beagle.set(BeagleState.AWAITING_APPROVAL)
        self.tts.speak(f"Confirm: {summary}?")
        if self.confirmer.confirm(summary):       # "yes" executes
            exec_result = self.dispatcher.dispatch(plan)
            self._reply(exec_result.speak, success=exec_result.ok)
            return self._record(transcript, device, plan, decision, route, redactions,
                                speak=exec_result.speak, executed=exec_result.ok,
                                decision_label="confirmed")
        msg = "Okay, cancelled."                  # "no"/silence aborts
        self._reply(msg, success=False)
        return self._record(transcript, device, plan, decision, route, redactions,
                            speak=msg, executed=False, decision_label="aborted")

    # --- T3 mobile man-in-the-middle (FR-7, FR-8) --------------------------

    def _handle_t3(self, transcript, device, plan, decision, route, redactions) -> Response:
        if self.approvals is None:
            msg = "That needs approval on your phone, which isn't set up here."
            return self._deferred(transcript, device, plan, decision, route, redactions, msg)

        summary = self._summarize(plan)
        # Record the transaction first so the approval row can reference it, and
        # so a denied/expired request still leaves a complete audit trail.
        txn_id = None
        if self.memory is not None:
            txn_id = self.memory.record_transaction(
                device=device, transcript=transcript, tier="T3", decision="pending",
                intent=plan.get("intent"), plan=plan, llm_route=route)

        self.beagle.set(BeagleState.AWAITING_APPROVAL)
        request_id = self.approvals.request(txn_id or "no-txn", summary)
        result = self.approvals.wait(request_id)

        if result == APPROVED:
            # consume() enforces single-use + unexpired (the executor guard).
            self.approvals.consume(request_id)
            exec_result = self.dispatcher.dispatch(plan)
            self._reply(exec_result.speak, success=exec_result.ok)
            speak, executed, label = exec_result.speak, exec_result.ok, "approved"
        elif result == DENIED:
            speak, executed, label = "Okay, cancelled.", False, "denied"
            self._reply(speak, success=False)
        else:  # expired
            speak, executed, label = "That timed out, so I didn't do it.", False, "aborted"
            self._reply(speak, success=False)

        if self.memory is not None and txn_id is not None:
            self.memory.update_transaction_outcome(
                txn_id, decision=label, result={"speak": speak, "executed": executed})
        return Response(speak=speak, tier="T3", route=route,
                        executed=executed, decision=label, redactions=redactions)

    # --- helpers -----------------------------------------------------------

    def _reply(self, text: str, success: bool) -> None:
        self.beagle.set(BeagleState.SPEAKING)
        self.tts.speak(text)
        self.beagle.set(BeagleState.SUCCESS if success else BeagleState.DENIED)
        self.beagle.set(BeagleState.SLEEPING)

    def _deferred(self, transcript, device, plan, decision, route, redactions, msg) -> Response:
        self._reply(msg, success=False)
        return self._record(transcript, device, plan, decision, route, redactions,
                            speak=msg, executed=False, decision_label="deferred")

    def _refuse(self, transcript, device, msg, tier, route, decision) -> Response:
        self._reply(msg, success=False)
        if self.memory is not None:
            self.memory.record_transaction(
                device=device, transcript=transcript, tier=tier,
                decision=decision, llm_route=route,
            )
        return Response(speak=msg, tier=tier, route=route, executed=False, decision=decision)

    def _record(self, transcript, device, plan, decision, route, redactions,
                speak, executed, decision_label) -> Response:
        if self.memory is not None:
            self.memory.record_transaction(
                device=device, transcript=transcript, tier=decision.tier,
                decision=decision_label, intent=plan.get("intent"), plan=plan,
                result={"speak": speak, "executed": executed}, llm_route=route,
            )
        return Response(speak=speak, tier=decision.tier, route=route,
                        executed=executed, decision=decision_label, redactions=redactions)
