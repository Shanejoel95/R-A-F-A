"""Policy engine — risk-tier classification (TRD §3, FR-4, SEC-7).

The single source of truth for "what can RAFA do without asking." classify()
maps a plan to a tier and whether mobile approval is required. Default-deny:
any unmatched intent is treated as the most sensitive tier (T3).

The engine operates on a plain dict so it has no pydantic/yaml import at call
time and stays trivially unit-testable. load_policy() reads tiers.yaml.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

_DEFAULT_POLICY_PATH = Path(__file__).resolve().parent / "tiers.yaml"

# Tiers that never execute autonomously / always gate. (PRD §2.3)
_APPROVAL_TIERS = {"T3"}
_SAME_DEVICE_CONFIRM_TIERS = {"T2"}
_ASSIST_ONLY_TIERS = {"T4"}


@dataclass(frozen=True)
class Decision:
    tier: str
    requires_approval: bool          # T3 -> mobile man-in-the-middle
    requires_same_device_confirm: bool  # T2 -> verbal "confirm?"
    assist_only: bool                # T4 -> never executed
    reason: str


class PolicyEngine:
    def __init__(self, policy: dict):
        self.default_tier: str = policy.get("default_tier", "T3")
        self.intents: dict = policy.get("intents", {})
        self.shell_allowlist = set(policy.get("shell_allowlist", []))

    def classify(self, plan: dict) -> Decision:
        """plan = {"intent": str, "command": Optional[str], ...}."""
        intent = plan.get("intent")
        if not intent or intent not in self.intents:
            # Default-deny (SEC-7): unknown intent is sensitive.
            return self._decision(
                self.default_tier,
                reason=f"unmatched intent '{intent}' -> default_tier",
            )

        tier = self.intents[intent]

        # run_shell is only T3 if the command is allowlisted; otherwise deny.
        if intent == "run_shell":
            command = (plan.get("command") or "").strip()
            if command not in self.shell_allowlist:
                return Decision(
                    tier="DENY",
                    requires_approval=False,
                    requires_same_device_confirm=False,
                    assist_only=False,
                    reason=f"shell command not in allowlist: {command!r}",
                )

        return self._decision(tier, reason=f"intent '{intent}' -> {tier}")

    def _decision(self, tier: str, reason: str) -> Decision:
        return Decision(
            tier=tier,
            requires_approval=tier in _APPROVAL_TIERS,
            requires_same_device_confirm=tier in _SAME_DEVICE_CONFIRM_TIERS,
            assist_only=tier in _ASSIST_ONLY_TIERS,
            reason=reason,
        )


def load_policy(path: Optional[Path] = None) -> PolicyEngine:
    """Load tiers.yaml into a PolicyEngine. Requires PyYAML at runtime."""
    import yaml  # local import keeps the module test-friendly without PyYAML

    path = path or _DEFAULT_POLICY_PATH
    with open(path, "r") as fh:
        policy = yaml.safe_load(fh)
    return PolicyEngine(policy)
