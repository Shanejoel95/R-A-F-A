"""Spend guard tests (SEC-10)."""

import datetime

from brain.intent.spend import SpendGuard


def test_allows_until_cap():
    g = SpendGuard(daily_cap_tokens=100)
    assert g.allow()
    g.record(60)
    assert g.allow()        # 40 left
    g.record(40)
    assert not g.allow()    # exhausted
    assert g.remaining == 0


def test_rolls_over_at_new_day():
    days = [datetime.date(2026, 6, 19)]
    g = SpendGuard(daily_cap_tokens=100, clock=lambda: days[0])
    g.record(100)
    assert not g.allow()
    days[0] = datetime.date(2026, 6, 20)  # next day
    assert g.allow()
    assert g.remaining == 100


def test_zero_cap_blocks_immediately():
    assert SpendGuard(daily_cap_tokens=0).allow() is False


def test_alert_fires_once_when_crossing_threshold():
    alerts = []
    g = SpendGuard(daily_cap_tokens=100, alert=alerts.append, alert_at=0.8)
    g.record(50)
    assert alerts == []            # below 80%
    g.record(35)                   # now 85% -> alert
    assert len(alerts) == 1 and "%" in alerts[0]
    g.record(10)                   # still over, must not re-alert same day
    assert len(alerts) == 1


def test_alert_resets_next_day():
    days = [datetime.date(2026, 6, 19)]
    alerts = []
    g = SpendGuard(daily_cap_tokens=100, clock=lambda: days[0],
                   alert=alerts.append, alert_at=0.8)
    g.record(90)
    assert len(alerts) == 1
    days[0] = datetime.date(2026, 6, 20)
    g.record(90)                   # new day, alert allowed again
    assert len(alerts) == 2
