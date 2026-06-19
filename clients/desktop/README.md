# RAFA Desktop Client (Tauri)

Hosts wake word + local STT + the task-executor bridge and renders the **beagle
avatar** (RAFA's visual). Not yet scaffolded — Tauri's generator is interactive
and needs the Rust + Node toolchains, so run it yourself:

```bash
# Prereqs: Rust (rustup), Node 20+, pnpm/npm
cd clients/desktop
npm create tauri-app@latest .      # choose: React + TypeScript
npm install @rive-app/react-canvas # beagle avatar (Rive state machine)
```

## What goes here (RAFA-Implementation-Plan §2–§4)

- `src-tauri/` — Rust core; spawns the local voice pipeline, talks to the Brain.
- `src/` — React/TS UI: status, live transcript, approval cards, log viewer.
- `voice/` — openWakeWord trigger + faster-whisper STT (audio stays on-device).
- `src/BeagleAvatar.tsx` — Rive `rafa-beagle.riv`, state machine `RafaState`,
  inputs `state` (sleeping|listening|thinking|speaking|awaiting_approval|
  success|denied|offline) and `amplitude` (0–1, TTS mouth-sync). Driven by a
  `useRafaState()` hook subscribed to pipeline/Brain events.

Wake word + STT run locally — **no audio leaves the device**. Only redacted
transcript text is published to the Brain over MQTT (Phase 2).
