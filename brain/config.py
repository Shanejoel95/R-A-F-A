"""Configuration + secrets loader for the RAFA Brain.

Stdlib-only on purpose: importing this must not require any third-party package,
so `make dev` (the Phase 0 heartbeat) runs on a bare Python install. Secrets are
read from the OS keychain on macOS when available, otherwise from a chmod-600
`.env` file (TRD NFR-S2 / SEC-3). Nothing here is ever logged.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

# brain/config/.env is the canonical secrets location (PRD §7). A repo-root
# .env is also honored for convenience during local dev.
_ENV_PATHS = [
    Path(__file__).resolve().parent / "config" / ".env",
    Path(__file__).resolve().parents[1] / ".env",
]


def _parse_env_file(path: Path) -> dict:
    """Minimal KEY=value parser. No external dependency on python-dotenv."""
    out: dict = {}
    if not path.is_file():
        return out
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        out[key.strip()] = value.strip().strip('"').strip("'")
    return out


def _keychain_get(service: str) -> str | None:
    """Read a generic password from the macOS keychain, if present."""
    try:
        result = subprocess.run(
            ["security", "find-generic-password", "-s", service, "-w"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            return result.stdout.strip() or None
    except (FileNotFoundError, subprocess.SubprocessError):
        pass
    return None


def get_secret(key: str, default: str | None = None) -> str | None:
    """Resolve a secret. Order: process env -> .env file -> macOS keychain."""
    if key in os.environ:
        return os.environ[key]
    for path in _ENV_PATHS:
        parsed = _parse_env_file(path)
        if key in parsed:
            return parsed[key]
    keychain = _keychain_get(f"rafa-{key}")
    if keychain is not None:
        return keychain
    return default


@dataclass
class Settings:
    """Runtime settings. Secrets are resolved lazily via get_secret()."""

    heartbeat_interval_s: int = field(
        default_factory=lambda: int(get_secret("RAFA_HEARTBEAT_INTERVAL_S", "60"))
    )
    log_level: str = field(
        default_factory=lambda: get_secret("RAFA_LOG_LEVEL", "INFO") or "INFO"
    )
    # LLM routing (see RAFA-Implementation-Plan §0). Routine tier first, escalate on demand.
    # routine_provider: 'claude' (Haiku via Anthropic) | 'kimi' (Kimi via Moonshot/OpenRouter)
    routine_provider: str = field(
        default_factory=lambda: (get_secret("RAFA_ROUTINE_PROVIDER", "claude") or "claude").lower()
    )
    routine_model: str = field(
        default_factory=lambda: get_secret("RAFA_ROUTINE_MODEL", "claude-haiku-4-5")
        or "claude-haiku-4-5"
    )
    escalation_model: str = field(
        default_factory=lambda: get_secret("RAFA_ESCALATION_MODEL", "claude-opus-4-8")
        or "claude-opus-4-8"
    )
    kimi_model: str = field(
        default_factory=lambda: get_secret("RAFA_KIMI_MODEL", "kimi-k2-0711-preview")
        or "kimi-k2-0711-preview"
    )
    # Moonshot international endpoint by default; use api.moonshot.cn for CN accounts.
    kimi_base_url: str = field(
        default_factory=lambda: get_secret("MOONSHOT_BASE_URL", "https://api.moonshot.ai/v1")
        or "https://api.moonshot.ai/v1"
    )
    gemini_model: str = field(
        default_factory=lambda: get_secret("RAFA_GEMINI_MODEL", "gemini-2.5-flash")
        or "gemini-2.5-flash"
    )
    # Gemini's OpenAI-compatible endpoint.
    gemini_base_url: str = field(
        default_factory=lambda: get_secret(
            "GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")
        or "https://generativelanguage.googleapis.com/v1beta/openai/"
    )
    # Hard spend cap (SEC-10). Cloud calls are blocked past this; checked in P1.
    daily_token_cap: int = field(
        default_factory=lambda: int(get_secret("RAFA_DAILY_TOKEN_CAP", "1000000"))
    )

    def anthropic_key(self) -> str | None:
        return get_secret("ANTHROPIC_API_KEY")

    def openrouter_key(self) -> str | None:
        return get_secret("OPENROUTER_API_KEY")

    def moonshot_key(self) -> str | None:
        return get_secret("MOONSHOT_API_KEY") or get_secret("KIMI_API_KEY")

    def gemini_key(self) -> str | None:
        return get_secret("GEMINI_API_KEY") or get_secret("GOOGLE_API_KEY")


settings = Settings()
