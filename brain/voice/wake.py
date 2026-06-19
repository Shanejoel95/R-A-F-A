"""Wake-word detector (FR-1, NFR-P1).

openWakeWord runs continuously on-device. The PRIVACY CONTRACT: audio is held in
a short local ring buffer and **never persisted or sent** until the wake word
fires (G-2). Import is guarded so a bare install doesn't pull in the model.

This is device-side in the real architecture (desktop/mobile client). It lives
in the Brain package for P1's in-process MVP and the latency harness.
"""

from __future__ import annotations

import logging
from typing import Callable, Optional

log = logging.getLogger("rafa.wake")


class WakeWordDetector:
    def __init__(self, wakeword: str = "rafa", threshold: float = 0.5,
                 on_wake: Optional[Callable[[], None]] = None):
        self.wakeword = wakeword
        self.threshold = threshold
        self.on_wake = on_wake
        self._model = None

    def _ensure_model(self):
        if self._model is None:
            try:
                from openwakeword.model import Model  # type: ignore
            except ImportError as exc:  # pragma: no cover - P1 dependency
                raise RuntimeError(
                    "openwakeword not installed (pip install openwakeword)"
                ) from exc
            # TODO(P1): point at the trained 'rafa' model file once produced.
            self._model = Model()
        return self._model

    def score(self, frame) -> float:
        """Score a single audio frame (16kHz int16). Returns wake probability."""
        model = self._ensure_model()
        preds = model.predict(frame)
        return max(preds.values()) if preds else 0.0

    def fired(self, frame) -> bool:
        hit = self.score(frame) >= self.threshold
        if hit:
            log.info("wake word detected (%s)", self.wakeword)
            if self.on_wake:
                self.on_wake()
        return hit
