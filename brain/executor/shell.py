"""Allowlisted shell executor (FR-15, defense in depth).

The policy engine already classifies `run_shell` as T3 and DENYs commands not in
the allowlist — but the executor MUST NOT trust that the gate ran. This module
re-verifies the allowlist at the point of execution, so a bug or bypass upstream
still can't run an arbitrary command. Commands run via shlex.split (never
shell=True), so there is no shell-metacharacter injection surface.
"""

from __future__ import annotations

import logging
import shlex
import subprocess

from brain.executor.system import ExecResult

log = logging.getLogger("rafa.executor.shell")


class ShellExecutor:
    def __init__(self, allowlist, timeout_s: int = 10):
        # Normalize on whitespace so "ls   -l" and "ls -l" compare equal.
        self._allow = {" ".join(c.split()) for c in allowlist}
        self._timeout = timeout_s

    def allowed(self, command: str) -> bool:
        return " ".join((command or "").split()) in self._allow

    def run(self, command: str) -> ExecResult:
        normalized = " ".join((command or "").split())
        if not self.allowed(normalized):
            # Hard block — never escalate to a real shell (FR-15).
            log.warning("blocked non-allowlisted shell command: %r", command)
            return ExecResult(False, "That command isn't on my allowlist, so I won't run it.",
                              detail=f"blocked: {command!r}")
        try:
            proc = subprocess.run(
                shlex.split(normalized), capture_output=True, text=True,
                timeout=self._timeout)
        except (subprocess.SubprocessError, OSError) as exc:
            return ExecResult(False, "That command failed to run.", detail=str(exc))
        out = (proc.stdout or proc.stderr).strip()
        ok = proc.returncode == 0
        speak = "Done." if ok else "That command returned an error."
        return ExecResult(ok, speak, detail=out[:2000])
