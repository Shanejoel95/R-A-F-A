"""Piper TTS wrapper (Phase 1, FR-10 / NFR-P4).

Streaming so speech starts before the full reply is ready. This is a thin stub:
wire it to the piper binary / piper-tts Python package in Phase 1. Kept import-
safe so the Phase 0 heartbeat doesn't depend on Piper being installed.
"""

from __future__ import annotations

import logging
from typing import Callable, Optional

log = logging.getLogger("rafa.tts")


class PiperTTS:
    """Streaming Piper wrapper. `speak` accepts an optional amplitude callback
    that receives 0-1 RMS per audio chunk — feed it to the beagle's `amplitude`
    Rive input for mouth-sync (RAFA-Implementation-Plan §1.2)."""

    def __init__(self, voice: str = "en_US-amy-medium"):
        self.voice = voice

    def speak(self, text: str, on_amplitude: Optional[Callable[[float], None]] = None) -> None:
        # TODO(P1): stream synthesis via the piper binary -> sounddevice, calling
        # on_amplitude(rms) per chunk so speech starts before full text is ready.
        log.info("TTS speak: %s", text)


# Module-level convenience used by the orchestrator's default wiring.
_default = PiperTTS()


def speak(text: str, on_amplitude: Optional[Callable[[float], None]] = None) -> None:
    _default.speak(text, on_amplitude)
