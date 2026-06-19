"""Shell allowlist enforcement tests (FR-15, defense in depth)."""

from brain.executor.shell import ShellExecutor


def test_allowlisted_command_runs():
    sh = ShellExecutor(allowlist=["echo hi", "ls"])
    # 'echo hi' is allowlisted and harmless; it should execute and succeed.
    res = sh.run("echo hi")
    assert res.ok and "hi" in res.detail


def test_non_allowlisted_command_blocked():
    sh = ShellExecutor(allowlist=["ls"])
    res = sh.run("rm -rf /")
    assert res.ok is False
    assert "allowlist" in res.speak.lower()
    assert "rm -rf" in res.detail        # logged what was blocked


def test_whitespace_normalized_match():
    sh = ShellExecutor(allowlist=["git status"])
    assert sh.allowed("git    status") is True
    assert sh.allowed("git status; rm x") is False   # not exact match -> blocked


def test_no_shell_metachar_injection():
    # Even an allowlisted prefix can't smuggle extra commands: the full string
    # must match exactly, so "ls && rm x" is not allowed.
    sh = ShellExecutor(allowlist=["ls"])
    assert sh.run("ls && rm x").ok is False
