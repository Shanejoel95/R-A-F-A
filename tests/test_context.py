"""Multi-turn context retrieval (P3; PRD §10 'continue what we were doing')."""

from brain.memory.store import MemoryStore


def test_recent_turns_oldest_first(tmp_path):
    store = MemoryStore(db_path=str(tmp_path / "rafa.db"))
    store.record_transaction(device="pc", transcript="what's my battery",
                             tier="T0", decision="auto", intent="query_info")
    store.record_transaction(device="pc", transcript="set volume to 30",
                             tier="T1", decision="auto", intent="set_volume")
    turns = store.recent_turns(limit=5)
    assert [t["transcript"] for t in turns] == ["what's my battery", "set volume to 30"]
    assert turns[-1]["intent"] == "set_volume"


def test_recent_turns_respects_limit_and_device(tmp_path):
    store = MemoryStore(db_path=str(tmp_path / "rafa.db"))
    for i in range(4):
        store.record_transaction(device="pc", transcript=f"pc-{i}",
                                 tier="T0", decision="auto", intent="query_info")
    store.record_transaction(device="mobile", transcript="phone-1",
                             tier="T0", decision="auto", intent="query_info")
    assert len(store.recent_turns(limit=2)) == 2
    assert [t["transcript"] for t in store.recent_turns(device="mobile")] == ["phone-1"]
