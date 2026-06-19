# RAFA — Step-by-Step Implementation Plan

**Companion to:** RAFA PRD v1.0 + TRD v1.0
**Document type:** Executable build plan (task-level)
**Status:** v1.0 — start here
**How to use this:** Work top-to-bottom. Each phase has an entry gate, an ordered task list, and an exit gate that maps to the PRD/TRD acceptance tests. Don't advance until the exit gate passes. Check items off as you go.

---

## 0. Decisions locked before writing code

These were left open in the PRD/TRD. They're decided here so you never block on them mid-build. All are reversible.

| Decision | Choice | Why |
|---|---|---|
| Brain language | **Python 3.11+** | Native clients for faster-whisper, openWakeWord, Piper, Ollama all live here. One language for the whole server. |
| Brain async model | **asyncio + paho-mqtt** (or `aiomqtt`) | Event-driven bus + concurrent approval waits without threads-spaghetti. |
| Approval channel (P2) | **Telegram bot** first | Zero infra, inline Approve/Deny buttons, works when app is backgrounded. ntfy (self-host) added P4 for the commercial-safe story. |
| RAFA avatar tech | **Rive** (`.riv` state machine), Lottie fallback | One animated beagle asset drives both desktop (React) and mobile (RN). MIT runtime → commercial-safe. State machine maps 1:1 to pipeline states. |
| STT (PC) | **faster-whisper** (`small.en` to start) | Fast on Apple Silicon, MIT, easy Python API. Stays **on-device** — preserves the audio-privacy contract. Swap to whisper.cpp for a pure-offline binary. |
| LLM — routine (default) | **Claude Haiku 4.5** (`claude-haiku-4-5`) | $1/$5 per 1M tok. Strong structured-output + tool use, low latency. Intent parsing is a cheap classification job → cheapest capable tier. **Kimi K2** (`moonshotai/kimi-k2` via OpenRouter, or Moonshot API) is the lower-cost alternative if call volume is high. |
| LLM — escalation (hard) | **Claude Opus 4.8** (`claude-opus-4-8`) | $5/$25 per 1M, adaptive thinking. For "think hard" / multi-step planning only. **Sonnet 4.6** (`claude-sonnet-4-6`, $3/$15) is the mid-tier if Opus is overkill. |
| LLM access | **Anthropic SDK** (Python `anthropic`); OpenRouter only for Kimi/non-Anthropic | One SDK for the Claude tiers; route Kimi through OpenRouter's OpenAI-compatible endpoint behind the same `cloud_llm` interface. |
| Config format | YAML for policy, `.env` for secrets (chmod 600) | Matches TRD §6.2 / NFR-S2. API keys live here too. |
| Intent contract | LLM returns **strict JSON** `{intent, slots, plan, confidence}` via structured outputs (`output_config.format`) + Pydantic validation | Makes FR-3 testable and stops free-text drift. Haiku 4.5 / Sonnet 4.6 / Opus 4.8 all support structured outputs natively. |

> **Host for build:** your Apple Silicon Mac (PRD §9). With no local LLM, the resource budget drops (~1GB RAM for wake/STT/TTS, no 4GB model) and a Pi 5 or €4.50 Hetzner VPS becomes a first-class target immediately — they only need to reach the Anthropic/OpenRouter API, not run a model.

> ⚠️ **What the API-brain decision changes vs. the PRD/TRD as written** (these were "local-first"; you chose hosted APIs):
> - **Privacy (G-2):** wake word + STT still run on-device — **no audio ever leaves your hardware**. But intent now needs the network: a **redacted transcript (text)** goes to the cloud on *every* command, not just hard ones. The "local LLM" differentiator weakens to *"audio-local, text-to-cloud."* The redaction step (PRD §6, FR-14, SEC-9) moves from Phase 3 to **Phase 1** because cloud is now the default path, not the exception.
> - **Cost (G-3):** no longer $0 ongoing — pay-per-call from day one. Hard spend caps (SEC-10) move from Phase 4 to **Phase 1**.
> - **Latency:** the ≤1.5s local target (NFR-P5) no longer covers the intent step. You're on the cloud path (NFR-P6, ≤2.5s) for every command. Use streaming TTS so speech starts before the full reply lands.
> - **Offline MVP:** Phase 1 is **online**, not offline. (Optional: keep a tiny hardcoded-intent fallback for a handful of T0 commands like battery/time so RAFA degrades gracefully with no network.)
> - **Default-deny still holds:** an unreachable API ⇒ the command can't be classified ⇒ treated as unclassified ⇒ T3/deny (never silently executed).

---

## 1. The RAFA beagle widget (the visual)

RAFA's on-screen presence is an **animated beagle dog**. It is the single anthropomorphic surface of the assistant on both clients. It is **state-driven**: every state below is an output of the voice pipeline / Brain, pushed to the client, so the dog always reflects what RAFA is actually doing.

### 1.1 Beagle states (drive the animation state machine)

| State | Trigger | Beagle behaviour |
|---|---|---|
| `sleeping` | Idle, no wake word | Curled up / eyes closed, slow breathing loop. Low-power: minimal frames. |
| `listening` | Wake word fired, capturing utterance | Head up, **ears perked**, alert eyes, subtle tail wag. Pulsing "listening" ring. |
| `thinking` | STT done → intent/LLM running | Head tilt, ears twitch, small "?" thought bubble; faster on cloud escalation. |
| `speaking` | TTS streaming a reply | Mouth/jaw moves in sync with audio amplitude; relaxed posture. |
| `awaiting_approval` | T3 request sent to phone | Sits at attention, looks toward phone, amber alert glow; "waiting for you" pose. |
| `success` | Action completed / approved | Happy tail wag, single bark pose, green flash. |
| `denied` / `error` | Deny, timeout, or failure | Ears drop, head lowers, red tint; brief "sad" loop then back to `sleeping`. |
| `offline` / `degraded` | Brain unreachable (watchdog) | Greyed-out beagle, "zzz/!" badge; matches `rafa/brain/status`. |

### 1.2 Tech & asset pipeline

- **Authoring:** one Rive file `rafa-beagle.riv` with a **State Machine** named `RafaState` and a single string/enum input `state` plus a float input `amplitude` (0–1) for mouth sync during `speaking`.
- **Desktop (Tauri/React):** `@rive-app/react-canvas`. Component `BeagleAvatar` subscribes to a `useRafaState()` hook fed by pipeline events.
- **Mobile (React Native):** `rive-react-native`. Same `.riv`, same input names → reuse the state-mapping logic.
- **Fallback:** if Rive authoring is a bottleneck, ship Lottie JSON per-state (`beagle_sleeping.json`, etc.) and cross-fade between them. Same `BeagleAvatar` public API so swapping is invisible to the rest of the UI.
- **Amplitude sync:** Brain/TTS publishes audio RMS frames (or the client computes them from the played buffer) → feed `amplitude` input so the jaw matches speech.

### 1.3 Where it's built in the timeline

- **P1:** Stub `BeagleAvatar` on desktop with the 4 core states (`sleeping`/`listening`/`thinking`/`speaking`) wired to local pipeline events. Static art is fine first; animation can be placeholder.
- **P2:** Add `awaiting_approval`, `success`, `denied` driven by policy/approval events over MQTT. Mirror avatar on the RN mobile app.
- **P4:** Final polished `.riv`, amplitude-synced mouth, `offline/degraded` from `rafa/brain/status`, accessibility (reduced-motion → static beagle).

**Asset task (parallel, non-blocking):** commission/produce the beagle art + Rive state machine while P1 logic is built. Treat as its own track so engineering isn't gated on art.

---

## 2. Phase 0 — Environment & scaffolding (~0.5 wk)

**Entry:** none. **Implements:** repo + toolchain. **Exit (TRD P0):** `make dev` brings up an empty Brain logging a heartbeat; both clients build and launch blank with a static beagle.

### Tasks
1. **Repo skeleton** per PRD §7:
   - `brain/` (Python package), `clients/desktop/` (Tauri), `clients/mobile/` (RN), `infra/`, `docs/` (move the PRD + TRD + this plan here), `README.md`.
   - `.gitignore` covering `.env`, certs, `*.riv` build artifacts if generated, model weights.
2. **Python env:** `pyproject.toml` (uv or poetry), pin deps: `paho-mqtt`/`aiomqtt`, `pydantic`, `pyyaml`, `faster-whisper`, `openwakeword`, `piper-tts`, `anthropic` (Claude SDK), `openai` (OpenRouter-compatible client for Kimi), `python-telegram-bot`, `pytest`. Put `ANTHROPIC_API_KEY` / `OPENROUTER_API_KEY` in the chmod-600 `.env`.
3. **Secrets wiring:** `brain/config/.env.example` (committed) + `.env` (chmod 600, gitignored). Loader reads keychain on macOS, falls back to `.env`. (NFR-S2 / SEC-3.)
4. **Brain entrypoint** `brain/main.py`: async loop, structured logging, prints a heartbeat every 60s (FR-12 seed).
5. **Desktop scaffold:** `npm create tauri-app` (React + TS). Add `@rive-app/react-canvas`. Render a static `BeagleAvatar` (`sleeping`).
6. **Mobile scaffold:** React Native (Expo bare or CLI) project that launches a blank screen + static beagle (`rive-react-native`).
7. **Tooling:** `Makefile` (`make dev`, `make test`, `make lint`); pre-commit (ruff/black for Python, eslint/prettier for TS); GitHub Actions skeleton running lint + `pytest` (TRD §11).
8. **Test fixtures dir:** `brain/tests/fixtures/` for transcript→intent golden files (used from P1 on).

**Exit checklist:** `make dev` ✓ heartbeat in log ✓ desktop window shows beagle ✓ mobile shows beagle ✓ CI green ✓.

---

## 3. Phase 1 — Core Voice Engine (offline MVP) (~1–2 wk)

**Entry:** P0 exit. **Implements:** FR-1, FR-2, FR-3, FR-5, FR-10; NFR-P1–P5. **Exit (TRD P1):** "Rafa, what's my battery?" → correct spoken reply, **offline**, ≤ 1.5 s; wake-word change applies on restart; no pre-wake audio leaves device.

> Everything in-process on the desktop client + a local Brain module call. No MQTT yet.

### Tasks
1. **Wake word** (`clients/desktop/voice/wake.py` or Rust-side): openWakeWord listening on mic. On detect → emit `wake` event. **Hard rule:** ring buffer is local; nothing persisted/sent pre-trigger (FR-1, G-2). Threshold configurable.
   - Beagle: `sleeping` → `listening` on wake.
2. **Utterance capture:** after wake, record until VAD silence or max 8s. Hand audio buffer to STT.
3. **STT** (`brain/stt/whisper.py`): faster-whisper `small.en`, runs offline. Returns transcript + latency. (FR-2, NFR-P2.)
   - Beagle: `listening` → `thinking`.
4. **Intent resolver — cloud** (`brain/intent/cloud_llm.py`): Anthropic SDK call to **Claude Haiku 4.5** (`claude-haiku-4-5`) with structured outputs forcing strict JSON `{intent, slots, plan, confidence}`; validate with Pydantic. Low confidence flags the request for escalation to Opus 4.8 (wired in P3). **Redaction runs before this call** (`brain/intent/redact.py`, FR-14/SEC-9) — strip emails/keys/phones from the transcript first. **Spend cap** (SEC-10): per-key hard cap + token logging from the first call. (FR-3, NFR-P6.)
5. **Action plan + minimal executor** (`brain/executor/system.py`) for the T0/T1 starter set:
   - `query_info` (battery, time) — read-only.
   - `open_app`, `set_volume` — macOS via `osascript`/`pmset`/`system_profiler`.
   - `start_timer`.
6. **TTS** (`brain/tts/piper.py`): Piper streaming, time-to-first-audio ≤ 300ms (NFR-P4). Speak every result (FR-10).
   - Beagle: `thinking` → `speaking` (feed amplitude), → `success`/`sleeping`.
7. **Orchestrator glue** (`brain/orchestrator.py`): `wake → stt → intent → (P1: execute directly) → tts`. Emits state events for the beagle.
8. **Beagle wiring (P1 scope):** `useRafaState()` hook subscribes to orchestrator events (local IPC/Tauri events) and drives the 4 core states.
9. **Latency harness:** script that times wake→first-audio across N runs, reports p50/p95 vs NFR-P5 (OBS-5 seed).
10. **Golden tests:** fixed transcript set → expected intent/plan JSON (FR-3 acceptance).

**Exit checklist:** "Rafa, what's my battery?" → correct spoken reply via cloud intent, ≤2.5s (NFR-P6) ✓ wake-word change on restart ✓ network capture shows **zero audio** outbound (only redacted text to the API) ✓ golden intent tests pass ✓ spend cap blocks calls past the limit ✓ beagle reflects all 4 states ✓.

---

## 4. Phase 2 — Cross-device sync & permission system (~2 wk)

**Entry:** P1 exit. **Implements:** FR-4, FR-6, FR-7, FR-8, FR-9, FR-13; SEC-2, SEC-7, SEC-8; NFR-P7. **Exit (TRD P2):** "Rafa, email the client the proposal" → phone push → Approve sends / Deny aborts; replayed/expired id rejected; unknown intent ⇒ T3; full transaction in audit log.

### Tasks
1. **Mosquitto broker** (`infra/mosquitto/`): install, TLS certs, `passwd` + per-client ACL so a client only pub/subs its own scope (SEC-2). Topics exactly per TRD §7.1.
2. **Extract Brain to a service:** desktop client no longer calls Brain in-process — it **publishes** `rafa/<device>/utterance` and **subscribes** `rafa/brain/response`. Brain subscribes utterances, publishes responses + `rafa/brain/status` (retained).
3. **Policy engine** (`brain/policy/engine.py` + `tiers.yaml` from TRD §6.2): `classify(plan) -> {tier, requires_approval}`. **Default-deny:** unmatched intent ⇒ T3 (FR-4, SEC-7). Unit-tested with fuzzed intents.
4. **Enforce the invariant in code** (TRD §7.3): `executor.run()` is unreachable for T3 without an `approved` result, for T2 without same-device confirm, and **never** for T4 (FR-9). Make this a hard guard, not a convention.
5. **T2 same-device confirm:** Brain asks "Confirm: <action>?" via TTS; client captures yes/no; silence/no aborts (FR-6).
   - Beagle: `awaiting_approval` (local variant) during the verbal confirm.
6. **Approval tokens** (`brain/approval/tokens.py`): signed (HMAC over `request_id|txn_id|exp`), single-use, TTL ≤ 60s. State machine: `pending→approved→consumed` / `denied` / `expired` (TRD §8). Persist in `approvals` table.
7. **Telegram approval gateway** (`brain/approval/telegram.py`): on T3, send message = action category + plain-language summary + inline `[Approve] [Deny]` buttons carrying `request_id`. Button tap → bot update → validate (pending, unexpired, issued) → mark consumed → execute once. Reuse/expiry rejected (FR-7, FR-8, SEC-8).
8. **Memory & audit** (`brain/memory/store.py`): SQLite per TRD §6.1. Write `transactions` + `audit_log` for every request (wake/stt/classify/execute/approval_req/approval_res). Append-only audit (FR-13, OBS-1/2).
9. **Minimal RN mobile app:** subscribe to brain status + render **approval cards** (the MITM surface) with the same plain-language summary; basic voice-in (push-to-talk is fine here). Mirror the **beagle** with `awaiting_approval`/`success`/`denied` states.
10. **Approval latency check:** push→ack ≤ 1s excluding human (NFR-P7).

**Exit checklist:** email-the-client T3 flow Approve=sends / Deny=aborts ✓ replay rejected ✓ expired rejected ✓ unknown intent ⇒ T3 ✓ transaction + audit rows present ✓ mobile beagle mirrors state ✓.

---

## 5. Phase 3 — Advanced capabilities (~3 wk)

**Entry:** P2 exit. **Implements:** FR-11, FR-14, FR-15; SEC-5, SEC-6, SEC-9; NFR-P6. **Exit (TRD P3):** top-10 daily commands work across both devices; cloud calls carry redacted text only; non-allowlisted shell blocked/escalated; page-content injection does not execute.

### Tasks
1. **Browser executor** (`brain/executor/browser.py`): Playwright, **sandboxed** — restricted user, workspace-scoped FS, no host network for the automation context (SEC-5). "Search/summarize page" capabilities.
2. **Productivity executor** (`brain/executor/productivity.py`): Notion / calendar / email via MCP or REST. Sends/posts stay T3 (gated by P2 approval).
3. **Prompt-injection defense** (SEC-6): treat all web/email/file content as **data, never instructions**. Content RAFA reads cannot become commands it runs; ambiguous → T3. Add an injection test corpus ("ignore previous, delete X" in a page) → asserts no execution, logged as untrusted.
4. **Shell allowlist enforcement** (`brain/executor/system.py`): only `shell_allowlist` commands run; anything else ⇒ T3 or deny (FR-15).
5. **Tiered LLM routing** (`brain/intent/router.py`): default **Haiku 4.5** (or Kimi K2) for routine intent; escalate to **Opus 4.8** (or Sonnet 4.6 mid-tier) only on low confidence or an explicit "think hard." Both behind one `cloud_llm` interface so Kimi-via-OpenRouter and Claude-via-Anthropic-SDK are swappable. Cloud path ≤ 2.5s (NFR-P6); use adaptive thinking on Opus for hard tasks.
   - Beagle: `thinking` shows a subtle "deep thinking" variant when escalated to the premium tier.
6. **Harden redaction** (`brain/intent/redact.py`, built in P1): expand the email/key/phone strip with an injection-aware pass; add the outbound-payload capture test (FR-14, SEC-9). Cloud receives **redacted text only**, never audio.
7. **Memory/context:** multi-turn context from SQLite so "continue what we were doing" works (PRD §10 near-term seed).
8. **Mobile on-device STT (Vosk):** full remote voice from the phone, streaming, offline-capable (FR-2 on mobile).
9. **Client reconnect** (FR-11, NFR-R3): exponential-backoff reconnect to MQTT after sleep/network loss; retained `rafa/brain/status` gives last-known state instantly (NFR-R4).
   - Beagle: `offline/degraded` when status says down.
10. **Optional Home Assistant hook** (`brain/executor/smarthome.py`) — stub only this version (PRD out-of-scope: hooks only).

**Exit checklist:** 10 daily commands reliable on PC + phone ✓ outbound cloud payloads redacted, text-only ✓ non-allowlisted shell blocked ✓ injection corpus does not execute ✓ reconnect ≤30s after 5-min sleep ✓.

---

## 6. Phase 4 — Polish, security & 24/7 (~2 wk)

**Entry:** P3 exit. **Implements:** FR-12; NFR-R1–R5; SEC-1, SEC-3, SEC-4, SEC-10. **Exit (TRD P4):** survives reboot/sleep/5-min net loss, reconnect ≤30s; kill Brain → restart ≤10s; unreachable >2min → phone alert; external port scan clean; secrets audit clean.

### Tasks
1. **Service install:** launchd (macOS) / systemd (Linux) units, `Restart=always`, `caffeinate` on Mac to prevent sleep (FR-12, NFR-R2). Same units for Mosquitto.
2. **Watchdog** (`brain/watchdog.py`): Brain self-pings every 60s; restart dead sub-services; if Brain unreachable > 2min → Telegram/ntfy alert to phone (NFR-R5, OBS-4).
3. **ntfy self-host option** (`brain/approval/ntfy.py` + `infra/`): commercial-safe push alternative to Telegram; same gateway contract (TRD §7.2). Make approval channel pluggable.
4. **Remote access:** WireGuard or Tailscale so phone reaches Brain off-LAN with **no inbound internet port** (SEC-1, SEC-4). Verify: external port scan clean; direct internet reach to broker fails; tunnel succeeds.
5. **Secrets hardening pass** (SEC-3): grep repo + git history → zero secrets; everything in keychain / chmod-600 `.env`.
6. **Spend caps** (SEC-10): hard per-key cloud spend cap; exceeding it blocks further cloud calls + fires alert. Daily token rollup (OBS-3).
7. **Polished clients:** status view, live transcript, **approval cards**, **log viewer** reading the audit store (OBS-2). Final **beagle** `.riv` with amplitude-synced mouth, all states, reduced-motion accessibility fallback.
8. **Latency percentiles** (OBS-5): p50/p95 tracked vs all NFR-P targets, shown in the UI.
9. **Security checklist run** (TRD §11): SEC-1..SEC-10 verified and recorded before "release."
10. **Runbook** in `docs/`: install, restart, rotate certs, revoke a device, recover from crash.

**Exit checklist:** chaos test (kill/sleep/netcut) recovers within targets ✓ port scan clean ✓ secrets audit clean ✓ spend cap enforced ✓ full audit trail visible in log viewer ✓ you trust it with T3 ✓.

---

## 7. Cross-cutting tracks (run in parallel with phases)

| Track | Runs during | Owner concern |
|---|---|---|
| **Beagle asset production** | P0→P4 | Rive `.riv` + state machine; non-blocking on engineering (placeholders until ready). |
| **Test suite** | every phase | A change is "done" only when its FR/NFR/SEC acceptance test passes (TRD §11). |
| **Audit/observability** | P2→P4 | Every transaction logged with intent, tier, decision, route, latency, tokens (OBS-1). |
| **License hygiene** | every phase | Ship only MIT/Apache/BSD; no XTTS v2 / Fish Speech in shipped builds (TRD §1). |

---

## 8. First week, concretely

If you want the shortest path to momentum:

1. Day 1: P0 tasks 1–4 — repo skeleton + Brain heartbeat + secrets loader.
2. Day 2: P0 tasks 5–8 — both clients launch with a static beagle; CI green.
3. Day 3–4: P1 tasks 1–3 — wake word → capture → faster-whisper transcript, offline.
4. Day 5: P1 tasks 4–6 — Claude Haiku 4.5 JSON intent (with redaction + spend cap) + battery/open-app/volume + Piper reply.
5. Day 6–7: P1 tasks 7–10 — orchestrator + beagle 4-state wiring + latency harness; hit the ≤1.5s exit gate.

Then you're standing at the P1 exit and the rest of the plan is sequenced for you.

---

### One-line build order
**P0** scaffold + static beagle → **P1** wake→STT (local) → Claude Haiku intent (cloud, redacted, spend-capped) → TTS, with 4 beagle states → **P2** MQTT + signed mobile approvals + full beagle states on both clients → **P3** executors + tiered LLM routing (Haiku/Kimi → Opus) + reconnect → **P4** harden, 24/7, polished Rive beagle, verify all SEC/NFR.
