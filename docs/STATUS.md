# RAFA — Build Status & Outstanding Work

Running tracker across all phases. **Done** = code + passing tests on disk.
**Deferred** = needs an interactive toolchain, API key, or hardware that can't be
run in this headless build environment. Update this file as items land.

Last updated: Phase 4 in progress. Test suite: see `make test`.

---

## ✅ Done (code + tests)

### Phase 0 — Scaffolding
- Repo skeleton, `pyproject.toml`, `Makefile`, CI-ready test layout
- Brain entrypoint + heartbeat (`brain/main.py`)
- Secrets loader: keychain → `.env` (`brain/config.py`)

### Phase 1 — Core voice engine (logic)
- Orchestrator pipeline wake→intent→policy→execute→TTS (`brain/orchestrator.py`)
- Policy engine + tiers (`brain/policy/`), default-deny
- Intent contract + cloud router (Claude/Kimi) + redaction (`brain/intent/`)
- System executor T0/T1: battery, time, volume, open app (`brain/executor/system.py`)
- Beagle avatar state machine (`brain/beagle.py`) + **live SVG preview** (`make beagle`)
- Spend guard (`brain/intent/spend.py`)

### Phase 2 — Sync & permissions
- MQTT bus + topic contracts (`brain/bus/mqtt.py`)
- Brain service: bus ⇄ orchestrator (`brain/service.py`)
- T2 same-device confirm + T3 mobile approval in orchestrator
- Approval manager (signed, single-use, TTL) + Telegram gateway (`brain/approval/`)
- Plain-language approval summaries (`brain/approval/summary.py`)
- SQLite persistence: transactions, approvals, audit log (`brain/memory/store.py`)
- Mosquitto config: TLS + per-client ACL + cert script (`infra/mosquitto/`)

### Phase 3 — Advanced capabilities
- Shell allowlist enforcement, defense-in-depth (`brain/executor/shell.py`)
- Prompt-injection defense + untrusted-content framing (`brain/security/injection.py`)
- Browser executor, sandboxed, untrusted output (`brain/executor/browser.py`)
- Productivity (Notion/email) + smart-home hook (`brain/executor/`)
- Multi-turn context (`store.recent_turns`)
- MQTT reconnect w/ exponential backoff (`brain/bus/mqtt.py`)
- Full dispatcher wiring new intents (`brain/executor/dispatch.py`)

### Phase 4 — Polish, security & 24/7
- Watchdog: liveness + sub-service restart + phone alert if stale (`brain/watchdog.py`),
  wired into `brain/main.py` (heartbeat + supervise loops)
- ntfy approval gateway, pluggable alternative to Telegram (`brain/approval/ntfy.py`)
- Spend caps: hard block + 80% approach alert / daily reset (`brain/intent/spend.py`)
- Latency percentiles p50/p95 vs NFR targets (`brain/bench/latency.py`)
- Service units: launchd plist + systemd unit, Restart=always + caffeinate (`infra/`)
- Remote access: WireGuard config template, no inbound port (`infra/wireguard/`)
- Audit-log viewer CLI (`brain/memory/viewer.py`, `make logs`) — OBS-2
- Runbook + security checklist (`docs/RUNBOOK.md`, `docs/SECURITY-CHECKLIST.md`)

---

## ⏳ Deferred — needs toolchain / keys / hardware

These are intentionally not buildable in a headless env. Grouped by what unblocks them.

### Needs the desktop toolchain (Rust + Node, Tauri CLI)
- [ ] Scaffold the **Tauri desktop client** (`clients/desktop/`) — currently a README
- [ ] Embed wake word (openWakeWord) + local STT (faster-whisper) in the client
- [ ] Desktop UI: status, live transcript, **log viewer**, approval cards
- [ ] Replace the SVG preview with the polished **Rive `.riv`** beagle (amplitude mouth-sync)

### Needs the mobile toolchain (React Native CLI, Xcode / Android Studio)
- [ ] Scaffold the **RN mobile app** (`clients/mobile/`) — currently a README
- [ ] Approval cards (the MITM surface) on mobile
- [ ] Mobile on-device STT (Vosk) for full remote voice
- [ ] Mirror the beagle avatar states on mobile

### Needs Python deps installed locally
- [ ] `pip install -e ".[browser]" && playwright install chromium` — real browsing
- [ ] Install voice deps (faster-whisper, openwakeword, piper-tts) and run the wake→STT→TTS loop
- [ ] Run `make beagle` wired to the **live orchestrator** instead of the demo loop

### Needs API keys / accounts (in `brain/config/.env`)
- [ ] `ANTHROPIC_API_KEY` (+ optional `OPENROUTER_API_KEY`) — live intent resolution
- [ ] Telegram bot token + chat id — live T3 approvals on the phone
- [ ] `NOTION_TOKEN`, `RESEND_API_KEY`, `HASS_URL/TOKEN` — live productivity / smart home
- [ ] ntfy topic (or self-host) — alternative approval channel

### Needs the always-on host / network (run on the deploy machine)
- [ ] Install launchd/systemd service units + `caffeinate` (files provided in `infra/`)
- [ ] Stand up Mosquitto with generated certs (`infra/mosquitto/gen-certs.sh`)
- [ ] WireGuard/Tailscale tunnel for off-LAN access (config in `infra/wireguard/`)
- [ ] Run the security checklist (`docs/SECURITY-CHECKLIST.md`) on the live system:
      external port scan, secrets-in-history grep, replay/expiry live tests

### Acceptance demos that need the above
- [ ] P1 exit: "Rafa, what's my battery?" spoken, offline, ≤1.5s (needs voice deps + mic)
- [ ] P2 exit: live phone Approve/Deny round trip (needs Telegram + broker)
- [ ] P3 exit: top-10 daily commands across PC + phone (needs both clients + keys)
- [ ] P4 exit: chaos test (kill/sleep/netcut) recovery within targets (needs host)
