"""RAFA Brain entrypoint.

Phase 0 deliverable: an empty Brain that logs a heartbeat (TRD §10 P0 exit).
Later phases bolt the MQTT subscriber, policy engine, and executor onto this
event loop. Kept dependency-free so `make dev` runs on a bare Python install.
"""

from __future__ import annotations

import asyncio
import logging
import signal

from brain.config import settings


def _configure_logging() -> None:
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s  %(levelname)-7s  %(name)s  %(message)s",
    )


log = logging.getLogger("rafa.brain")


async def heartbeat(watchdog=None) -> None:
    """Self-check loop. Proves liveness to the watchdog each tick (FR-12)."""
    tick = 0
    while True:
        log.info("heartbeat tick=%d state=up", tick)
        if watchdog is not None:
            watchdog.heartbeat()
        tick += 1
        await asyncio.sleep(settings.heartbeat_interval_s)


async def supervise(watchdog) -> None:
    """Watchdog supervision loop: restart dead sub-services, alert if stale."""
    while True:
        await asyncio.sleep(settings.heartbeat_interval_s / 2 or 30)
        status = watchdog.tick()
        if status != "up":
            log.warning("watchdog reports brain status=%s", status)


async def main() -> None:
    _configure_logging()
    log.info("RAFA Brain starting (routine=%s escalation=%s)",
             settings.routine_model, settings.escalation_model)

    # Watchdog: alert + status sinks default to logging here; the service wires
    # them to the approval gateway (phone alert) and the bus (rafa/brain/status).
    from brain.watchdog import Watchdog
    watchdog = Watchdog(
        alert=lambda msg: log.warning("PHONE ALERT: %s", msg),
        status_sink=lambda s: log.info("status -> %s", s),
    )

    loop = asyncio.get_running_loop()
    stop = asyncio.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:  # pragma: no cover - Windows
            pass

    tasks = [asyncio.create_task(heartbeat(watchdog)),
             asyncio.create_task(supervise(watchdog))]
    await stop.wait()
    log.info("RAFA Brain shutting down")
    for t in tasks:
        t.cancel()
    for t in tasks:
        try:
            await t
        except asyncio.CancelledError:
            pass


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
