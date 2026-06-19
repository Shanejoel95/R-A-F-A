"""Golden intent/tier fixtures (FR-3 / FR-4).

For each fixture transcript, the expected intent must classify to the expected
risk tier against the REAL policy/tiers.yaml. Validates the policy file itself,
not just an inline copy. Skips gracefully if PyYAML isn't installed.
"""

import json
from pathlib import Path

import pytest

FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "intents.json").read_text())


@pytest.fixture(scope="module")
def policy():
    pytest.importorskip("yaml")
    from brain.policy.engine import load_policy
    return load_policy()


@pytest.mark.parametrize("case", FIXTURES, ids=[c["transcript"] for c in FIXTURES])
def test_expected_intent_classifies_to_expected_tier(policy, case):
    plan = {"intent": case["expected"]["intent"]}
    decision = policy.classify(plan)
    assert decision.tier == case["expected"]["tier"]


def test_contract_validates_a_model_response():
    pytest.importorskip("pydantic")
    from brain.intent.contract import IntentResult

    payload = {
        "intent": "set_volume",
        "slots": {"level": 30},
        "plan": {"intent": "set_volume", "slots": {"level": 30}, "command": None},
        "confidence": 0.92,
    }
    parsed = IntentResult(**payload)
    assert parsed.plan.intent == "set_volume"
    assert 0.0 <= parsed.confidence <= 1.0
