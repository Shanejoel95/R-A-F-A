"""Beagle avatar state model (RAFA-Implementation-Plan §1).

RAFA's on-screen presence is an animated beagle whose pose mirrors the pipeline.
The Brain is the source of truth for these states; the desktop/mobile clients
render them via the Rive state machine (input `state`). In Phase 1 the
controller logs transitions and forwards them to an optional sink — Phase 2
replaces the sink with an MQTT publish so both clients stay in sync.
"""

from __future__ import annotations

import enum
import logging
from typing import Callable, List, Optional

log = logging.getLogger("rafa.beagle")


class BeagleState(str, enum.Enum):
    SLEEPING = "sleeping"            # idle, no wake word
    LISTENING = "listening"         # wake fired, capturing utterance
    THINKING = "thinking"           # STT done -> intent/LLM running
    SPEAKING = "speaking"           # TTS streaming a reply
    AWAITING_APPROVAL = "awaiting_approval"  # T3 sent to phone (P2)
    SUCCESS = "success"             # action completed / approved
    DENIED = "denied"               # deny / timeout / failure
    OFFLINE = "offline"             # Brain unreachable (P4 watchdog)
    ERROR = "error"


# Sink receives (state, amplitude); amplitude (0-1) drives mouth-sync on SPEAKING.
Sink = Callable[[BeagleState, float], None]


class BeagleController:
    def __init__(self, sink: Optional[Sink] = None):
        self._sink = sink
        self.state: BeagleState = BeagleState.SLEEPING
        self.history: List[BeagleState] = [self.state]

    def set(self, state: BeagleState, amplitude: float = 0.0) -> None:
        self.state = state
        self.history.append(state)
        log.debug("beagle -> %s (amp=%.2f)", state.value, amplitude)
        if self._sink is not None:
            self._sink(state, amplitude)
