# RAFA — Product Requirements Document & Technical Implementation Plan

**Document type:** PRD + Build Plan
**Status:** v1.0 — ready to start building
**Author note:** This is an engineering specification. Where a component's license matters for commercial use (you're building a services business), the license is called out explicitly. "Commercial-safe" = permissive (MIT / Apache-2.0 / BSD); "⚠ restricted" = non-commercial or paid-for-commercial.

---

## 1. Vision & Product Overview

**Product name:** RAFA — *Realtime Adaptive Function Assistant*
**Tagline:** *"Always on. Always yours. Ask, confirm, done."*

**Vision**
RAFA is a private, always-available voice assistant that hears a wake word, understands natural language, and executes real tasks across your PC and phone — while keeping you in control. Anything sensitive routes through your phone for an explicit one-tap approval before it runs. It is local-first (your audio and data stay on your hardware by default), cost-near-zero, and built entirely on open-source components.

**Core personality (Nadal × JARVIS)**

| Trait (from Nadal) | How it shows up in RAFA |
|---|---|
| Tenacity | Retries failed tasks, recovers from network drops, never silently gives up — reports state. |
| Precision | Confirms intent before irreversible actions; exact, no guessing on destructive ops. |
| Energy | Fast wake-to-response (<1.5s target), short crisp spoken replies. |
| Control / discipline | Tiered permission model; refuses to overstep; logs everything. |
| (from JARVIS) Calm competence | Dry, brief, professional tone. Status-first. No filler. |

**Key differentiators**

| # | Differentiator | Why it matters |
|---|---|---|
| 1 | **Mobile man-in-the-middle approval** | Sensitive/irreversible actions require explicit phone confirmation. Security is a *feature*, not an afterthought. |
| 2 | **Local-first privacy** | Wake-word + STT + (optionally) the LLM run on-device. No audio leaves your machine unless you opt into cloud for hard tasks. |
| 3 | **Hybrid brain** | Cheap/local model for routine, cloud model only for genuinely hard reasoning → near-zero cost. |
| 4 | **Cross-platform, single brain** | One central "Brain" service; PC and phone are clients that share state. |
| 5 | **Commercial-safe by construction** | Stack chosen so the whole thing can be productized later without license landmines. |

---

## 2. Core Features & Capabilities

### 2.1 Voice interaction
- **Always-listening wake word** (e.g. "Rafa"). Only a tiny wake-word model runs continuously on-device — **no audio is streamed or stored** until the wake word fires. This is the privacy contract.
- On wake: capture utterance → STT → intent → action → spoken (TTS) + optional on-screen response.
- Barge-in (interrupt RAFA mid-reply), configurable wake word, push-to-talk fallback.

### 2.2 Task execution categories

| Category | Example commands | Primary device |
|---|---|---|
| System control | "Open VS Code", "set volume to 30%", "lock the screen", "what's my battery" | PC |
| Web / browser automation | "Search Hetzner ARM pricing", "fill this form", "summarize this page" | PC |
| Productivity | "Add a task to Notion", "draft a reply to the last email", "start a 25-min timer" | PC / Mobile |
| Personal assistant | "What's on my calendar", "remind me at 6pm", "weather tomorrow" | Either |
| Knowledge / Q&A | "Explain MQTT QoS levels", "convert 3.3V logic to…" | Either |
| Smart home (optional) | "Turn off the office light", "is the door locked" | Either → hub |
| Comms (gated) | "Email the client the proposal", "send Shane the update on Slack" | PC (Tier-3 confirm) |

### 2.3 Permission & security framework (the heart of RAFA)

Every intent is assigned a **risk tier** before execution. The tier decides whether RAFA acts, notifies, or requires mobile approval.

| Tier | Description | Examples | Behaviour |
|---|---|---|---|
| **T0 — Auto** | Read-only / no side effects | Q&A, read calendar, check battery, start a timer | Execute immediately |
| **T1 — Notify** | Reversible, low impact | Open app, play music, set volume | Execute, log, brief spoken confirm |
| **T2 — Same-device confirm** | Moderate, reversible | Create calendar event, draft (not send) a message | Verbal "confirm?" on the active device |
| **T3 — Mobile MITM confirm** | Sensitive / external / hard-to-undo | Send email or DM, post to a channel, delete files, run a system-modifying shell command, unlock a smart lock | **Push to phone → one-tap Approve/Deny → only then execute** |
| **T4 — Assist-only (never autonomous)** | Security/financial critical | Change passwords, disable security, move money | RAFA prepares/guides; the human performs it manually |

Tiers are configurable per-intent in a policy file. **Default-deny** for anything unclassified (treated as T3).

### 2.4 24/7 operation architecture (overview)
- A central **Brain** service runs as a managed daemon (systemd / LaunchAgent) on an always-on host.
- Devices (PC, phone) connect to the Brain over a local-network message bus (MQTT) or, when remote, an encrypted tunnel.
- **Heartbeat + watchdog**: the Brain self-checks on an interval and auto-restarts crashed sub-services. Devices reconnect automatically after sleep/network loss.

---

## 3. System Architecture

### 3.1 High-level architecture

```mermaid
graph TD
    subgraph Devices["Client Devices"]
        PC["💻 Desktop Client<br/>(Tauri)<br/>wake word + STT + executor"]
        MOB["📱 Mobile Client<br/>(React Native)<br/>wake word + STT + approval UI"]
    end

    subgraph Bus["Message Bus (local-first)"]
        MQTT["🔀 MQTT Broker<br/>(Mosquitto)<br/>TLS, auth"]
    end

    subgraph BrainHost["Always-On Host (Mac / Pi / mini-PC / VPS)"]
        BRAIN["🧠 Brain Service<br/>Intent → Plan → Risk Tier → Dispatch"]
        POLICY["🛡 Policy Engine<br/>risk tiers + default-deny"]
        MEM["🗂 Memory & Logs<br/>(SQLite + Markdown)"]
        TTS["🔊 TTS Service<br/>(Piper / Kokoro)"]
        LLM_LOCAL["🤖 Local LLM<br/>(Ollama)"]
    end

    subgraph Cloud["Cloud (optional, hard tasks only)"]
        LLM_CLOUD["☁️ Cloud LLM<br/>(Sonnet / Gemini Flash via OpenRouter)"]
    end

    subgraph Push["Approval Channel"]
        NTFY["🔔 ntfy / Telegram<br/>push + action buttons"]
    end

    PC <--> MQTT
    MOB <--> MQTT
    MQTT <--> BRAIN
    BRAIN --> POLICY
    BRAIN --> MEM
    BRAIN --> TTS
    BRAIN --> LLM_LOCAL
    BRAIN -. "only when needed" .-> LLM_CLOUD
    BRAIN -- "T3 approval request" --> NTFY
    NTFY -- "Approve / Deny" --> MOB
```

### 3.2 Frontend (clients)
- **Desktop (Tauri):** Rust core + web (React/TS) UI. Lightweight (~10–20 MB vs Electron's ~150 MB), cross-platform (Win/Mac/Linux). Hosts wake-word detection, local STT, and the **task executor** (system control, browser automation). Tauri is what the popular open-source dictation app *Handy* is built on — proven pattern.
- **Mobile (React Native):** wake-word + on-device STT + the **approval UI** (the MITM surface) + remote voice access to the Brain. React Native chosen for one codebase across Android/iOS and mature native module support for audio/wake-word SDKs.

### 3.3 Backend / Brain
A small service (Python or Node) that:
1. Receives a transcript + source device.
2. Resolves **intent** (local LLM by default; cloud only if confidence low or task hard).
3. Builds an **action plan** (which tool/command).
4. Runs the plan through the **Policy Engine** → risk tier.
5. Executes directly, asks for same-device confirm, or fires a **mobile approval request**.
6. Returns a spoken result via TTS and logs the whole transaction.

### 3.4 Communication protocol
- **Primary bus:** MQTT (Mosquitto broker) — lightweight pub/sub, perfect for device↔brain, TLS + username/password/ACL.
  - Topics: `rafa/<device>/utterance`, `rafa/brain/response`, `rafa/approval/request`, `rafa/approval/result`.
- **Approval push:** **ntfy** (self-hostable, open-source push with action buttons) or a **Telegram bot** (zero infra, inline Approve/Deny buttons). Either delivers the T3 confirmation to your phone even when the app is backgrounded.
- **Remote access (away from home LAN):** WireGuard tunnel or a Tailscale network so the phone reaches the Brain securely without exposing any port to the internet.

### 3.5 Data flow: voice → intent → execution

```mermaid
sequenceDiagram
    participant U as User
    participant D as Device (PC/Mobile)
    participant B as Brain
    participant P as Policy Engine
    participant X as Executor
    participant T as TTS

    U->>D: "Rafa" (wake word, local)
    D->>D: STT (local, faster-whisper / whisper.cpp)
    D->>B: transcript + device id (MQTT)
    B->>B: intent + plan (local LLM; cloud if hard)
    B->>P: classify(plan)
    alt T0/T1
        P-->>B: allow
        B->>X: execute
    else T2
        P-->>B: confirm here
        B->>T: "Confirm: <action>?"
        U->>D: "yes"
        B->>X: execute
    else T3
        P-->>B: require mobile approval
        Note over B: see §3.6
    end
    X-->>B: result
    B->>T: synthesize reply
    T-->>U: spoken response
    B->>B: log transaction
```

### 3.6 Data flow: mobile man-in-the-middle approval (T3)

```mermaid
sequenceDiagram
    participant B as Brain
    participant N as ntfy / Telegram
    participant M as Mobile (user)
    participant X as Executor

    B->>B: build human-readable summary + signed request_id (TTL 60s)
    B->>N: push("Approve sending email to client?")  [Approve] [Deny]
    N->>M: notification with action buttons
    alt Approve within TTL
        M->>N: Approve(request_id)
        N->>B: result = approved
        B->>X: execute action
        X-->>B: done
        B-->>M: "Sent."
    else Deny or timeout
        M->>N: Deny(request_id)  (or no response)
        N->>B: result = denied/expired
        B->>X: ABORT
        B-->>M: "Cancelled."
    end
```

Key properties: each request carries a **signed, single-use, short-TTL id** (replay-proof); RAFA **never** executes a T3 action without a matching `approved` result; deny or timeout = hard abort.

---

## 4. Detailed Tech Stack (Low / No Cost)

> All picks are runnable for **$0 ongoing** on your existing Apple Silicon Mac. Cloud is optional and pay-per-call only.

### 4.1 Speech-to-Text (STT)

| Tool | License | Runs on | Latency | Best for | Verdict |
|---|---|---|---|---|---|
| **faster-whisper** | MIT (commercial-safe) | CPU/GPU, Mac/PC | Low (≈4× vanilla Whisper) | Self-hosted accuracy | **Primary (server/PC)** |
| **whisper.cpp** | MIT | On-device, Metal/Vulkan | Low | Fully offline desktop | **Primary (desktop offline)** |
| **Vosk** | Apache-2.0 | CPU-only, mobile | Streaming | Constrained / mobile | **Mobile fallback** |
| Moonshine v2 | open | Edge (27–192 MB) | Very low | Wearables / low-power | Optional mobile |
| Voxtral (Mistral) | Apache-2.0 | Self-host, streaming | Low | "Model to watch" | Optional upgrade |
| NVIDIA Parakeet | open | **NVIDIA GPU only** | Fastest | If you add an NVIDIA box | Optional |

Recommendation: **faster-whisper** (or **whisper.cpp** for pure offline) on PC; **Vosk** on mobile for streaming. Whisper is MIT, 99+ languages, and has the largest tooling ecosystem.

### 4.2 Text-to-Speech (TTS)

| Tool | License | Footprint | Quality | Verdict |
|---|---|---|---|---|
| **Piper** | MIT (commercial-safe) | Tiny, fast | Good, natural | **Primary voice** — low latency |
| **Kokoro-82M** | Apache-2.0 (commercial-safe) | 82M, tiny | High for size | **Edge / mobile voice** |
| **Chatterbox-Turbo** | MIT (commercial-safe) | ~350M | Premium, emotion + cloning | Upgrade for a distinctive RAFA voice |
| XTTS v2 | ⚠ non-commercial (CPML) | Medium | Excellent cloning | Prototype only — **not for the business** |
| Fish Speech | ⚠ weights open, commercial needs paid license | Medium | Top-tier CJK | Avoid for commercial unless licensed |

Recommendation: **Piper** for fast default replies; switch to **Chatterbox-Turbo** if you want a custom, emotive "RAFA voice" — both MIT, so commercially safe.

### 4.3 Wake word

| Tool | License | Notes |
|---|---|---|
| **openWakeWord** | open-source | Custom wake words ("Rafa"), runs on CPU. **Primary.** |
| Picovoice Porcupine | free tier (⚠ commercial limits) | Very accurate, great mobile SDKs; check tier limits before productizing. |
| Vosk keyword spotting | Apache-2.0 | Reuse your STT engine for simple wake detection. |

### 4.4 LLM brain (local + cloud hybrid)

| Layer | Tool | Cost | Use |
|---|---|---|---|
| **Local default** | **Ollama** + Qwen / Llama 8–14B | $0 | Intent parsing, routine commands, offline |
| **Cloud escalation** | Gemini 2.5 Flash or MiniMax via **OpenRouter** | ~$/mo (cheap) | Hard reasoning, long context |
| **Cloud premium** | Claude Sonnet 4.6 (escalation only) | pay-per-call | Complex code/planning |

Route cheap-first, escalate only on low confidence or explicit "think hard" tasks → keeps cost near zero. (If you'd rather not build the orchestration yourself, **OpenClaw** can serve as the Brain's agent layer and you bolt the voice I/O onto it.)

### 4.5 Clients & services

| Concern | Tool | License |
|---|---|---|
| Desktop client | **Tauri** (Rust + React/TS) | MIT/Apache |
| Mobile client | **React Native** | MIT |
| Message bus | **Mosquitto (MQTT)** | EPL/EDL |
| Push/approval | **ntfy** (self-host) or **Telegram bot** | Apache-2.0 / free |
| Always-on service | systemd (Linux) / LaunchAgent (macOS) | — |
| Remote networking | **WireGuard** or **Tailscale** | GPL / free tier |
| Memory & logs | SQLite + Markdown | Public domain |

---

## 5. Step-by-Step Development Roadmap

```mermaid
gantt
    title RAFA Build Roadmap
    dateFormat  YYYY-MM-DD
    section P1 Core Voice (MVP)
    Wake + STT + TTS loop      :p1, 2026-06-20, 14d
    section P2 Sync + Permissions
    MQTT bus + mobile approval :p2, after p1, 14d
    section P3 Advanced
    Executors + LLM hybrid     :p3, after p2, 21d
    section P4 Polish + Deploy
    Security, UI, 24/7         :p4, after p3, 14d
```

### Phase 1 — Core Voice Engine (MVP) · ~1–2 weeks (10–20 hrs)
**Goal:** speak to RAFA on the PC, get a spoken answer, no networking yet.
- Wake word ("Rafa") via openWakeWord (local).
- STT via whisper.cpp / faster-whisper.
- Local LLM via Ollama for intent + a handful of T0/T1 actions (open app, set volume, Q&A).
- TTS via Piper.
- **Exit criteria:** end-to-end "Rafa, what's my battery?" → spoken reply, <2s, fully offline.

### Phase 2 — Cross-device Sync & Permission System · ~2 weeks (15–25 hrs)
**Goal:** the phone becomes the approval gate.
- Stand up Mosquitto (MQTT) with TLS + auth.
- Move the Brain into its own service; PC client publishes transcripts to it.
- Build the **Policy Engine** + risk tiers + default-deny.
- Wire the **mobile MITM flow** via ntfy/Telegram (Approve/Deny buttons, signed TTL request ids).
- Minimal RN mobile app: receive approvals, basic voice in.
- **Exit criteria:** "Rafa, email the client the proposal" → phone buzzes → tap Approve → it sends; tap Deny → it aborts.

### Phase 3 — Advanced Capabilities · ~3 weeks (25–40 hrs)
**Goal:** real usefulness.
- Executors: browser automation (Playwright), Notion/calendar/email integrations (MCP or APIs), smart-home hook (optional, via Home Assistant).
- LLM hybrid routing (local → cloud escalation via OpenRouter).
- Memory (SQLite) + context; per-intent policy tuning.
- Mobile on-device STT (Vosk) for full remote voice.
- **Exit criteria:** RAFA reliably handles your top 10 daily commands across both devices.

### Phase 4 — Polish, Security & Deployment · ~2 weeks (15–25 hrs)
**Goal:** trustworthy and always-on.
- Harden (see §6): TLS everywhere, secret management, sandboxed executor, audit log.
- Clean UI on both clients (status, transcript, approval cards, log viewer).
- 24/7 service install + watchdog + auto-reconnect.
- **Exit criteria:** survives reboots, sleep, and network drops; full audit trail; you trust it with T3 actions.

**Total realistic effort:** ~65–110 focused hours over ~8 weeks part-time.

---

## 6. Security & Privacy Architecture

**Permission model**
- Tiered (T0–T4, §2.3), **default-deny** for unclassified intents.
- Policy lives in a versioned file you control; every change is logged.
- T3 approvals are **single-use**, **signed**, **short-TTL (≈60s)** — no replay, no stale approvals.

**Data encryption**
- In transit: TLS on MQTT; WireGuard/Tailscale for any off-LAN traffic. **No inbound ports opened to the internet.**
- At rest: secrets in OS keychain / an encrypted `.env` (chmod 600), never in source or config. Logs and memory on an encrypted disk.

**Local vs cloud processing**
- Wake word, STT, and routine intent run **on-device** → audio never leaves your hardware by default.
- Cloud LLM is opt-in, used only for hard tasks, and receives **text** (a redacted transcript), never raw audio.

**Mobile confirmation mechanism**
- The phone is the trust anchor for sensitive actions. The Brain can *propose* a T3 action but **cannot execute it** without a matching `approved` result tied to the request's signed id.
- Approval cards show a **plain-language summary** of exactly what will happen ("Send email to client@acme.de with subject 'Proposal'") so you approve the action, not a vague label.

**Prompt-injection & executor safety**
- Treat all web/email/file content as untrusted: content RAFA *reads* can never become commands it *runs*.
- The executor runs **sandboxed** (restricted user, workspace-scoped filesystem, no host network for browser automation containers).
- Allowlist the shell commands RAFA may run; anything outside it is auto-T3 or denied.

---

## 7. Folder Structure & Code Architecture

```
rafa/
├── brain/                      # central service (Python or Node)
│   ├── main.py                 # entrypoint, MQTT subscriber, heartbeat
│   ├── intent/                 # LLM intent + plan builder
│   │   ├── local_llm.py        # Ollama client
│   │   └── cloud_llm.py        # OpenRouter / Anthropic, escalation
│   ├── policy/
│   │   ├── tiers.yaml          # intent → risk tier map (default-deny)
│   │   └── engine.py           # classify() + approval orchestration
│   ├── executor/
│   │   ├── system.py           # OS control (allowlisted)
│   │   ├── browser.py          # Playwright automation (sandboxed)
│   │   ├── productivity.py     # Notion / calendar / email
│   │   └── smarthome.py        # optional (Home Assistant)
│   ├── approval/
│   │   ├── ntfy.py             # push + Approve/Deny webhook
│   │   └── tokens.py           # signed, single-use, TTL request ids
│   ├── tts/piper.py
│   ├── memory/store.py         # SQLite + markdown logs
│   └── config/.env             # secrets (gitignored, chmod 600)
│
├── clients/
│   ├── desktop/                # Tauri app
│   │   ├── src-tauri/          # Rust core
│   │   └── src/                # React/TS UI (status, transcript, logs)
│   │   └── voice/              # wake word (openWakeWord) + STT (whisper.cpp)
│   └── mobile/                 # React Native app
│       ├── src/voice/          # wake word + Vosk STT
│       └── src/approval/       # Approve/Deny cards (the MITM UI)
│
├── infra/
│   ├── mosquitto/              # MQTT broker config + ACLs + TLS certs
│   ├── systemd/ launchd/       # 24/7 service units
│   └── wireguard/              # remote-access tunnel config
│
├── docs/                       # this PRD, API contracts, runbook
└── README.md
```

Design principles: the **Brain is the only component that executes**; clients only capture voice and render. Policy and executor are separate modules so you can audit "what can RAFA do" and "what needs approval" independently.

---

## 8. Potential Challenges & Solutions

| Challenge | Risk | Solution |
|---|---|---|
| **Latency** (wake→reply feels slow) | Poor UX | On-device wake+STT; small local model for routine; stream TTS (Piper) so speech starts before full text is ready; escalate to cloud only when needed. |
| **Battery drain** (always-listening on phone) | Phone dies | Run only the *wake-word* model continuously (tiny, low power); full STT/LLM activate post-wake. Offer push-to-talk mode on mobile. |
| **Always-on reliability** | RAFA "dies" silently | systemd/launchd auto-restart + watchdog heartbeat; clients auto-reconnect after sleep/network loss; health endpoint pings your phone if Brain is down. |
| **Privacy / accidental capture** | Trust breach | Hard rule: no audio leaves device pre-wake-word; visible "listening" indicator; local-only mode toggle; transcripts redacted before any cloud call. |
| **Prompt injection via web/email** | Hijacked actions | Untrusted content can't become commands; executor allowlist; anything ambiguous → T3 approval. |
| **False wake / misfires** | Unwanted actions | Tune wake-word threshold; require T2/T3 confirm for anything with side effects, so a misfire can't do damage on its own. |
| **Cloud cost creep** | Surprise bill | Default to local/cheap models; hard spend caps on API keys; log token spend; slow any background polling. |
| **License contamination** (productizing later) | Legal | Stick to MIT/Apache picks (flagged in §4); avoid XTTS v2 / Fish Speech for commercial builds. |
| **Cross-device state conflicts** | Inconsistent behaviour | Single source of truth = Brain; clients are stateless renderers; MQTT retained messages for last-known status. |

---

## 9. Deployment & 24/7 Operation Strategy

**Where the Brain lives (cheapest reliable → most flexible):**

| Option | Cost | 24/7? | Notes |
|---|---|---|---|
| **Your Apple Silicon Mac** (always plugged, sleep disabled) | $0 | Yes if it stays awake | Best for local-only, GPU for Whisper/LLM. Use `caffeinate` + LaunchAgent. |
| **Raspberry Pi 5 / mini-PC** | one-time ~$80–150 | Yes | Low power, dedicated, doesn't tie up your laptop. Offload LLM to cloud or run small local model. |
| **Hetzner CAX11 VPS** (2 vCPU/4GB ARM) | ~$4.50/mo | Yes | True always-on independent of home power/network. Cloud LLM (no local GPU). |
| **Oracle Always-Free** | $0 | Yes-ish | Generous specs, but finicky signup and idle-reclaim risk. |

**Recommended:** start on the **Mac** (free, local-first, fastest to build). For real independence later, move the Brain to a **Pi 5 at home** (keeps audio/LLM local) or a **Hetzner VPS** (if you accept cloud LLM). Phones connect over the LAN, or over **WireGuard/Tailscale** when you're out — **never** expose the broker to the open internet.

**Keep-alive recipe:**
- Brain + Mosquitto installed as services (systemd / launchd), `Restart=always`.
- Watchdog: Brain pings itself every 60s; if a sub-service is dead, restart it; if the Brain itself is unreachable for N minutes, ntfy alerts your phone.
- Clients: exponential-backoff reconnect to MQTT after sleep/network loss; MQTT retained "last status" so a reconnecting device knows current state instantly.

---

## 10. Future Roadmap (Phase 2 & 3 features)

| Horizon | Feature | Value |
|---|---|---|
| Near | Multi-turn context + memory ("continue what we were doing") | Feels like an assistant, not a command line. |
| Near | Custom RAFA voice (Chatterbox-Turbo, MIT) with emotion | Distinct, branded personality. |
| Near | Proactive heartbeat tasks (morning brief, calendar nudges) — drafts only, gated | JARVIS-style "ahead of you" feel, safely. |
| Mid | Multi-user / household profiles with per-user policy | Family or team use. |
| Mid | Smart-home via Home Assistant (local) | "Lights, locks, climate" without cloud. |
| Mid | Offline mode parity (no cloud needed at all) | Full privacy + works without internet. |
| Far | On-device fine-tuned intent model | Faster, more accurate, fully private. |
| Far | Productized "RAFA-as-a-service" for your DACH clients | Turns the build into a commercial offering — which is why §4 stays license-clean. |

---

### Appendix — Build order in one line
**Phase 1:** wake→STT→local LLM→TTS on PC (offline MVP) → **Phase 2:** MQTT + mobile Approve/Deny → **Phase 3:** real executors + hybrid LLM → **Phase 4:** harden, polish, run 24/7. Start on the Mac, move the Brain to a Pi or €4.50 VPS when you want it independent.
```
