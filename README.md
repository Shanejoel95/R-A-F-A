# RAFA — Realtime Adaptive Function Assistant

> *"Always on. Always yours. Ask, confirm, done."*

A private, always-available voice assistant: hears a wake word, understands
natural language, and executes real tasks across PC and phone — with sensitive
actions gated behind a one-tap phone approval. Wake word + speech-to-text run
**on-device** (no audio ever leaves your hardware); intent runs on a hosted LLM
brain (redacted text only). RAFA's visual is an animated **beagle** whose pose
mirrors what the assistant is doing.

See [`RAFA-PRD-and-Implementation-Plan.md`](RAFA-PRD-and-Implementation-Plan.md),
[`RAFA-TRD.md`](RAFA-TRD.md), and the build plan
[`RAFA-Implementation-Plan.md`](RAFA-Implementation-Plan.md).

## Layout

```
brain/        Central Brain service (Python) — the only component that executes
  intent/     Cloud LLM brain: contract, redaction, Claude/Kimi clients, router
  policy/     Risk-tier engine + tiers.yaml (default-deny)
  executor/   System control (T0/T1 starter set); browser/productivity later
  approval/   Signed, single-use, TTL approval tokens (T3 mobile MITM)
  tts/        Piper text-to-speech
  memory/     SQLite transactions + append-only audit log
clients/      desktop/ (Tauri) and mobile/ (React Native) — voice I/O + beagle
infra/        mosquitto/ (MQTT), launchd/ (24/7), wireguard/ (remote access)
tests/        Unit tests (policy, redaction, approval tokens)
```

## Quick start (Phase 0)

```bash
make install     # brain deps + dev tools (needs network)
make test        # run the unit suite
make dev         # start the Brain heartbeat loop  (Phase 0 exit check)
```

`make dev` needs no third-party packages — it runs on a bare Python install and
logs a heartbeat. `make test` needs `pytest` (`pip install pytest`).

## LLM brain (API-based)

| Tier | Model | Use |
|---|---|---|
| Routine (default) | Claude Haiku 4.5 (`claude-haiku-4-5`) — or Kimi K2 via OpenRouter | Intent parsing, routine commands |
| Escalation | Claude Opus 4.8 (`claude-opus-4-8`) — or Sonnet 4.6 mid-tier | Hard reasoning, "think hard" |

Set keys in `brain/config/.env` (copy from `.env.example`, `chmod 600`).

## Status

**Phase 0 complete** — Brain heartbeat, config/secrets loader, policy engine +
redaction + approval tokens.

**Phase 1 in progress** — the wake → STT → cloud-intent → execute → TTS flow:
- [orchestrator.py](brain/orchestrator.py) — the full state machine, enforcing
  the tier invariant (only T0/T1 auto-execute; T2/T3 deferred to P2; T4 never
  executes; DENY refused) and driving the beagle (THINKING→SPEAKING→SUCCESS/
  DENIED→SLEEPING).
- [spend.py](brain/intent/spend.py) — hard daily token cap (SEC-10).
- [dispatch.py](brain/executor/dispatch.py) — intent→executor (battery, time,
  volume, open-app, timer).
- [beagle.py](brain/beagle.py) — avatar state model + sink for the clients.
- Device-side wrappers ([wake](brain/voice/wake.py), [capture](brain/voice/capture.py),
  [whisper STT](brain/stt/whisper.py), [pipeline](brain/voice/pipeline.py)) and a
  [latency harness](brain/bench/latency.py).
- **48 unit tests pass** (`make test`), incl. golden intent→tier fixtures.

Remaining for Phase 1 exit (needs hardware + an `ANTHROPIC_API_KEY`):
`pip install -e ".[dev]"`, train the "rafa" wake model, and run the live
mic→Claude→Piper loop end-to-end against the ≤2.5s cloud target. See the plan.
