"""Brain service — bus ⇄ orchestrator (Phase 2).

In P1 the desktop client called the orchestrator in-process. In P2 the Brain is
its own service: clients publish `rafa/<device>/utterance`, the service runs the
orchestrator, and it publishes `rafa/brain/response`. This is the only component
that executes (G-5). Wire it with a real MqttBus in production or a fake bus in
tests — it only depends on the bus's start()/publish_response() surface.
"""

from __future__ import annotations

import logging

log = logging.getLogger("rafa.service")


class BrainService:
    def __init__(self, bus, orchestrator):
        self._bus = bus
        self._orch = orchestrator

    def start(self) -> None:
        log.info("BrainService starting; subscribing to utterances")
        self._bus.start(self._on_utterance)

    def stop(self) -> None:
        self._bus.stop()

    def _on_utterance(self, payload: dict) -> None:
        txn_id = payload.get("txn_id", "")
        transcript = payload.get("transcript", "")
        device = payload.get("device", "pc")
        if not transcript:
            log.warning("utterance with no transcript (txn=%s)", txn_id)
            return
        try:
            response = self._orch.process(transcript, device=device)
            self._bus.publish_response(txn_id, response.speak, status="ok")
        except Exception as exc:  # never let one bad utterance kill the service
            log.exception("orchestrator failed on txn=%s: %s", txn_id, exc)
            self._bus.publish_response(
                txn_id, "Something went wrong handling that.", status="error")
