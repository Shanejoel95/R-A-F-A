"""Watchdog tests (FR-12, NFR-R2/R5, OBS-4) with an injected clock."""

from brain.watchdog import Watchdog


class FakeClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def advance(self, secs):
        self.t += secs


def test_healthy_heartbeat_stays_up():
    clk = FakeClock()
    wd = Watchdog(down_after_s=120, clock=clk)
    clk.advance(30)
    wd.heartbeat()
    assert wd.tick() == "up"


def test_stale_heartbeat_goes_degraded_then_down_and_alerts():
    clk = FakeClock()
    alerts = []
    statuses = []
    wd = Watchdog(down_after_s=120, clock=clk,
                  alert=alerts.append, status_sink=statuses.append)
    clk.advance(70)                 # > half of 120 -> degraded
    assert wd.tick() == "degraded"
    clk.advance(60)                 # now 130s stale -> down + alert
    assert wd.tick() == "down"
    assert len(alerts) == 1
    assert "unreachable" in alerts[0]
    assert statuses[-1] == "down"


def test_alert_fires_once_per_outage():
    clk = FakeClock()
    alerts = []
    wd = Watchdog(down_after_s=60, clock=clk, alert=alerts.append)
    clk.advance(120); wd.tick()
    clk.advance(30);  wd.tick()     # still down, must not re-alert
    assert len(alerts) == 1
    # recovery, then a new outage -> a second alert is allowed
    wd.heartbeat()
    clk.advance(120); wd.tick()
    assert len(alerts) == 2


def test_dead_subservice_is_restarted():
    clk = FakeClock()
    wd = Watchdog(clock=clk)
    restarts = []
    healthy = {"v": False}
    wd.register("stt", check=lambda: healthy["v"], restart=lambda: restarts.append(1))
    assert wd.tick()  # returns status; stt unhealthy -> restarted
    assert restarts == [1]
    healthy["v"] = True
    wd.heartbeat(); wd.tick()
    assert restarts == [1]  # no further restart once healthy


def test_failing_check_counts_as_unhealthy():
    wd = Watchdog()
    restarts = []
    def boom(): raise RuntimeError("probe failed")
    wd.register("broker", check=boom, restart=lambda: restarts.append(1))
    wd.check_subservices()
    assert restarts == [1]
