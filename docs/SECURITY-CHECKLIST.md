# RAFA Security Checklist (TRD §9, §11)

Run before each release / after infra changes. Each item maps to a SEC-* /
NFR-S* requirement and has a concrete verification. Code-enforced items have
automated tests (`make test`); host/network items are manual on the live system.

| ID | Requirement | How to verify | Enforced by |
|---|---|---|---|
| SEC-1 | No inbound internet port on Brain/broker | `nmap` from outside the LAN → no open ports; only WG UDP authenticated | infra (WG/firewall) — **manual** |
| SEC-2 | MQTT TLS + auth + per-client ACL | anonymous connect rejected; `rafa-pc` cannot pub `rafa/mobile/*` | `infra/mosquitto/` — **manual** |
| SEC-3 | Secrets only in keychain / `chmod 600 .env`, gitignored | `git log -p \| grep -iE 'api[_-]?key\|token\|secret'` → nothing; `.env` not tracked | `.gitignore` + **manual grep** |
| SEC-4 | Off-LAN access only via WireGuard/Tailscale | direct internet → broker fails; over tunnel succeeds | infra — **manual** |
| SEC-5 | Executor sandboxed (restricted user, scoped FS, no host net for browser) | systemd hardening flags set; browser context has no profile/downloads | `infra/systemd` + `browser.py` — **manual + test** |
| SEC-6 | Untrusted content can't become commands | injection corpus → flagged, framed as data, never executed | `test_injection.py`, `test_browser_injection.py` — **✅ test** |
| SEC-7 | Default-deny: unmatched intent ⇒ T3 | fuzz random intents → all T3/deny | `test_policy.py`, `test_orchestrator.py` — **✅ test** |
| SEC-8 | T3 approvals signed, single-use, TTL ≤ 60s | replay rejected; expired rejected | `test_tokens.py`, `test_approval_manager.py` — **✅ test** |
| SEC-9 | Cloud payloads redacted (emails/keys/phones) | capture outbound → redaction applied on both tiers | `test_redact.py`, `test_router_redaction.py` — **✅ test** |
| SEC-10 | API keys carry hard spend caps | exceed cap → cloud calls blocked + alert fired | `test_spend.py` — **✅ test** |
| NFR-S5 | No pre-wake audio leaves device | network capture during idle → 0 bytes audio | wake module — **manual (live)** |

## Release gate
A release is blocked unless:
1. `make test` is green (covers SEC-6,7,8,9,10 + FR acceptance).
2. The **manual** rows above are re-verified on the live host and dated below.

### Verification log
| Date | Verifier | Manual rows checked | Notes |
|---|---|---|---|
| _pending first deploy_ | | | |
