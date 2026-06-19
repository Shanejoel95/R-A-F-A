# 24/7 service install — Phase 4

Run the Brain + Mosquitto as managed services with `Restart=always` (FR-12,
NFR-R2). macOS uses launchd (LaunchAgent); Linux (Pi/VPS) uses systemd.

- macOS: `com.rafa.brain.plist` -> `~/Library/LaunchAgents/`, with `caffeinate`
  so the host doesn't sleep (PRD §9).
- Linux: `rafa-brain.service` with `Restart=always`, `WatchdogSec`.

The watchdog (`brain/watchdog.py`, Phase 4) pings every 60s and pushes a phone
alert via Telegram/ntfy if the Brain is unreachable > 2 min (NFR-R5).
