"""Speech-to-text via faster-whisper (FR-2, NFR-P2).

Runs on-device — audio never leaves the machine. `small.en` to start; tune the
model size against the latency budget. Import guarded so a bare install / the
Phase 0 heartbeat doesn't require the model.
"""

from __future__ import annotations

import logging

log = logging.getLogger("rafa.stt")


class WhisperSTT:
    def __init__(self, model_size: str = "small.en", device: str = "auto",
                 compute_type: str = "int8"):
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self._model = None

    def _ensure_model(self):
        if self._model is None:
            try:
                from faster_whisper import WhisperModel  # type: ignore
            except ImportError as exc:  # pragma: no cover - P1 dependency
                raise RuntimeError(
                    "faster-whisper not installed (pip install faster-whisper)"
                ) from exc
            self._model = WhisperModel(self.model_size, device=self.device,
                                       compute_type=self.compute_type)
        return self._model

    def transcribe(self, audio) -> str:
        """Transcribe int16/float32 samples (16kHz mono) to text."""
        import numpy as np

        model = self._ensure_model()
        samples = np.asarray(audio)
        if samples.dtype != np.float32:
            samples = samples.astype("float32") / 32768.0
        segments, _ = model.transcribe(samples, language="en", beam_size=1)
        text = " ".join(seg.text for seg in segments).strip()
        log.info("stt: %r", text)
        return text
