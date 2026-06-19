"""Latency harness (OBS-5, NFR-P targets).

Times each pipeline stage and reports p50/p95 against the budget. Works with
real components or fakes — pass callables that perform each stage. With the API
brain the relevant end-to-end target is the cloud path (NFR-P6 <= 2.5s), not the
local <= 1.5s.
"""

from __future__ import annotations

import statistics
import time
from dataclasses import dataclass
from typing import Callable, Dict, List

# stage -> target milliseconds (NFR-P1..P6)
TARGETS_MS: Dict[str, float] = {
    "wake": 300,
    "stt": 700,
    "intent_cloud": 2000,
    "tts_first_audio": 300,
    "end_to_end_cloud": 2500,
}


@dataclass
class StageStats:
    name: str
    p50: float
    p95: float
    target: float

    @property
    def ok(self) -> bool:
        return self.p95 <= self.target


def _percentile(values: List[float], pct: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    k = max(0, min(len(s) - 1, int(round((pct / 100) * (len(s) - 1)))))
    return s[k]


def time_stage(fn: Callable[[], None], runs: int = 20) -> List[float]:
    samples = []
    for _ in range(runs):
        t0 = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - t0) * 1000)
    return samples


def summarize(name: str, samples: List[float]) -> StageStats:
    return StageStats(
        name=name,
        p50=_percentile(samples, 50),
        p95=_percentile(samples, 95),
        target=TARGETS_MS.get(name, float("inf")),
    )


def report(stages: Dict[str, List[float]]) -> List[StageStats]:
    rows = [summarize(name, samples) for name, samples in stages.items()]
    for r in rows:
        flag = "ok " if r.ok else "OVER"
        print(f"[{flag}] {r.name:18s} p50={r.p50:7.1f}ms  p95={r.p95:7.1f}ms  "
              f"target={r.target:.0f}ms")
    return rows
