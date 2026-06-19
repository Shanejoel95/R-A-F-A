"""System-control executor (T0/T1 starter set, Phase 1).

The Brain is the only component that executes (PRD §7). This module covers the
allowlisted macOS system actions used in the MVP. Each handler is small and
auditable. Browser/productivity/smarthome executors arrive in Phase 3.
"""

from __future__ import annotations

import datetime
import shutil
import subprocess
from dataclasses import dataclass


@dataclass
class ExecResult:
    ok: bool
    speak: str          # short spoken reply (FR-10)
    detail: str = ""


def battery() -> ExecResult:
    """T0: read battery. macOS `pmset -g batt`."""
    if not shutil.which("pmset"):
        return ExecResult(False, "I can't read the battery on this system.")
    out = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=5).stdout
    pct = next((tok.rstrip("%;") for tok in out.split() if tok.rstrip("%;").isdigit()
                and "%" in tok), None)
    if pct:
        return ExecResult(True, f"Battery is at {pct} percent.", out.strip())
    return ExecResult(False, "I couldn't determine the battery level.", out.strip())


def current_time() -> ExecResult:
    now = datetime.datetime.now().strftime("%-I:%M %p")
    return ExecResult(True, f"It's {now}.")


def set_volume(level: int) -> ExecResult:
    """T1: set output volume 0-100. macOS osascript."""
    level = max(0, min(100, int(level)))
    if not shutil.which("osascript"):
        return ExecResult(False, "I can't set the volume on this system.")
    subprocess.run(["osascript", "-e", f"set volume output volume {level}"], timeout=5)
    return ExecResult(True, f"Volume set to {level} percent.")


def open_app(name: str) -> ExecResult:
    """T1: open an application by name. macOS `open -a`."""
    if not shutil.which("open"):
        return ExecResult(False, "I can't open apps on this system.")
    proc = subprocess.run(["open", "-a", name], capture_output=True, text=True, timeout=10)
    if proc.returncode == 0:
        return ExecResult(True, f"Opening {name}.")
    return ExecResult(False, f"I couldn't open {name}.", proc.stderr.strip())
