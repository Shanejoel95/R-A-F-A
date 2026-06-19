"""Policy engine tests (FR-4 / SEC-7)."""

from brain.policy.engine import PolicyEngine

POLICY = {
    "default_tier": "T3",
    "intents": {
        "query_info": "T0",
        "open_app": "T1",
        "create_event": "T2",
        "send_email": "T3",
        "run_shell": "T3",
        "move_money": "T4",
    },
    "shell_allowlist": ["git status", "ls"],
}


def engine():
    return PolicyEngine(POLICY)


def test_mapped_intents_get_mapped_tier():
    assert engine().classify({"intent": "query_info"}).tier == "T0"
    assert engine().classify({"intent": "open_app"}).tier == "T1"
    assert engine().classify({"intent": "create_event"}).tier == "T2"


def test_unknown_intent_is_default_deny_t3():
    d = engine().classify({"intent": "frobnicate_the_widget"})
    assert d.tier == "T3"
    assert d.requires_approval is True


def test_missing_intent_is_t3():
    assert engine().classify({}).tier == "T3"


def test_t3_requires_mobile_approval():
    assert engine().classify({"intent": "send_email"}).requires_approval is True


def test_t2_requires_same_device_confirm():
    d = engine().classify({"intent": "create_event"})
    assert d.requires_same_device_confirm is True
    assert d.requires_approval is False


def test_t4_is_assist_only_never_executes():
    d = engine().classify({"intent": "move_money"})
    assert d.assist_only is True
    assert d.requires_approval is False


def test_run_shell_allowlisted_is_t3():
    assert engine().classify({"intent": "run_shell", "command": "git status"}).tier == "T3"


def test_run_shell_not_allowlisted_is_denied():
    d = engine().classify({"intent": "run_shell", "command": "rm -rf /"})
    assert d.tier == "DENY"
    assert d.requires_approval is False
