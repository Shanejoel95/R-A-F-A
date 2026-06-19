"""In-process voice pipeline (Phase 1 MVP — no bus yet).

Drives the device-side half: sleeping -> (wake) listening -> capture ->
(STT) thinking -> hand transcript to the Orchestrator, which takes it from
THINKING through SPEAKING to SUCCESS/DENIED. In Phase 2 this is replaced by the
desktop client publishing the transcript over MQTT; the Orchestrator is unchanged.

Hardware-dependent (mic + models), so it's wired but not unit-tested — the
Orchestrator it feeds is fully tested with fakes.
"""

from __future__ import annotations

import logging

from brain.beagle import BeagleController, BeagleState
from brain.voice import capture
from brain.voice.wake import WakeWordDetector

log = logging.getLogger("rafa.pipeline")


class VoicePipeline:
    def __init__(self, orchestrator, stt, beagle: BeagleController,
                 detector: WakeWordDetector, device: str = "pc"):
        self.orchestrator = orchestrator
        self.stt = stt
        self.beagle = beagle
        self.detector = detector
        self.device = device

    def run_once(self):
        """One wake->reply cycle. Returns the Orchestrator Response (or None)."""
        self.beagle.set(BeagleState.LISTENING)
        audio = capture.record_utterance()
        self.beagle.set(BeagleState.THINKING)
        transcript = self.stt.transcribe(audio)
        if not transcript:
            self.beagle.set(BeagleState.SLEEPING)
            return None
        return self.orchestrator.process(transcript, device=self.device)
