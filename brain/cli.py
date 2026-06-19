"""Text console for testing the Brain without a mic (Phase 1 dev tool).

Type a command as if you'd spoken it; it runs the full orchestrator path
(intent -> policy -> execute/refuse -> TTS -> beagle) and prints what RAFA would
say plus the beagle state transitions.

Two modes:
  --fake   (default) a tiny rule-based resolver, NO API key needed. Real T0/T1
           executors run for real (e.g. "what's my battery" hits pmset on macOS).
  --cloud  the real Claude/Kimi router. Needs ANTHROPIC_API_KEY in the env or
           brain/config/.env.

Usage:
  python -m brain.cli                       # interactive, fake resolver
  python -m brain.cli "what's my battery"   # one-shot
  python -m brain.cli --cloud "set volume to 30"
"""

from __future__ import annotations

import logging
import re
import sys
from dataclasses import dataclass, field

from brain.beagle import BeagleController, BeagleState
from brain.executor.dispatch import Dispatcher
from brain.orchestrator import Orchestrator
from brain.policy.engine import load_policy
from brain.intent.spend import SpendGuard
from brain.tts import piper


@dataclass
class _Route:
    result: dict
    route: str = "rule"
    redactions: list = field(default_factory=list)


class RuleResolver:
    """Offline stand-in for the cloud LLM so you can test with no API key."""

    def resolve(self, text: str) -> _Route:
        low = text.lower()
        num = re.search(r"\d+", low)
        n = int(num.group()) if num else None

        if any(w in low for w in ("battery", "charge", "power")):
            plan = {"intent": "query_info", "slots": {"topic": "battery"}}
        elif "time" in low:
            plan = {"intent": "query_info", "slots": {"topic": "time"}}
        elif "volume" in low and n is not None:
            plan = {"intent": "set_volume", "slots": {"level": n}}
        elif "timer" in low and n is not None:
            plan = {"intent": "start_timer", "slots": {"minutes": n}}
        elif low.startswith("open ") or " open " in f" {low}":
            name = low.split("open", 1)[1].strip() or "Finder"
            plan = {"intent": "open_app", "slots": {"name": name}}
        elif any(w in low for w in ("email", "send", "message")):
            plan = {"intent": "send_email", "slots": {}}        # T3 -> deferred in P1
        else:
            plan = {"intent": "unknown"}                         # -> default-deny T3
        return _Route({"intent": plan["intent"], "plan": plan, "confidence": 0.99})


def _make_resolver(use_cloud: bool):
    if use_cloud:
        from brain.intent import router
        return router  # router.resolve(text) -> RouteResult
    return RuleResolver()


def _beagle_sink(state: BeagleState, amplitude: float) -> None:
    print(f"    \U0001F415 beagle -> {state.value}")


def main(argv: list) -> int:
    logging.basicConfig(level=logging.WARNING)
    use_cloud = "--cloud" in argv
    args = [a for a in argv if a not in ("--cloud", "--fake")]
    one_shot = " ".join(args).strip() or None

    orch = Orchestrator(
        resolver=_make_resolver(use_cloud),
        policy=load_policy(),
        dispatcher=Dispatcher(),
        tts=piper,
        beagle=BeagleController(sink=_beagle_sink),
        spend=SpendGuard(daily_cap_tokens=1_000_000),
    )

    def run(line: str) -> None:
        try:
            resp = orch.process(line, device="pc")
        except RuntimeError as exc:  # e.g. missing API key in --cloud mode
            print(f"    [error] {exc}")
            return
        print(f'    RAFA: "{resp.speak}"')
        print(f"    [tier={resp.tier} route={resp.route} executed={resp.executed} "
              f"decision={resp.decision}]")

    mode = "cloud" if use_cloud else "fake"
    if one_shot:
        print(f'> {one_shot}   ({mode} resolver)')
        run(one_shot)
        return 0

    print(f"RAFA text console ({mode} resolver). Type a command, or 'quit'.")
    try:
        while True:
            line = input("> ").strip()
            if line.lower() in ("quit", "exit", "q"):
                break
            if line:
                run(line)
    except (EOFError, KeyboardInterrupt):
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
