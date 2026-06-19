"""Utterance capture with simple energy VAD (Phase 1).

After the wake word fires, record until a silence gap or a max duration, then
hand the buffer to STT. Energy VAD (RMS threshold) keeps it dependency-light;
swap for webrtcvad later if needed. `sounddevice` import is guarded.
"""

from __future__ import annotations

import logging

log = logging.getLogger("rafa.capture")

SAMPLE_RATE = 16_000
FRAME_MS = 30
MAX_UTTERANCE_S = 8.0
SILENCE_HANG_S = 0.8


def _rms(frame) -> float:
    import numpy as np  # local import; numpy ships with faster-whisper

    if len(frame) == 0:
        return 0.0
    x = np.asarray(frame, dtype="float32") / 32768.0
    return float(np.sqrt(np.mean(x * x)))


def is_speech(frame, threshold: float = 0.015) -> bool:
    """Energy gate for a single int16 frame. Pure-ish: only needs numpy."""
    return _rms(frame) >= threshold


def record_utterance(max_s: float = MAX_UTTERANCE_S):
    """Block-record one utterance from the default mic. Returns int16 samples.

    Requires `sounddevice`. Stops on SILENCE_HANG_S of silence after speech, or
    at max_s. Returns a numpy int16 array suitable for faster-whisper.
    """
    try:
        import numpy as np
        import sounddevice as sd
    except ImportError as exc:  # pragma: no cover - P1 dependency
        raise RuntimeError("sounddevice/numpy not installed") from exc

    frame_len = int(SAMPLE_RATE * FRAME_MS / 1000)
    collected = []
    silence = 0.0
    spoke = False
    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16",
                        blocksize=frame_len) as stream:
        for _ in range(int(max_s * 1000 / FRAME_MS)):
            frame, _ = stream.read(frame_len)
            frame = frame.reshape(-1)
            collected.append(frame)
            if is_speech(frame):
                spoke = True
                silence = 0.0
            elif spoke:
                silence += FRAME_MS / 1000
                if silence >= SILENCE_HANG_S:
                    break
    return np.concatenate(collected) if collected else np.zeros(0, dtype="int16")
