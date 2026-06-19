# RAFA Runbook

Operate, recover, and maintain a running RAFA. Assumes the Brain runs on an
always-on host (Mac / Pi 5 / VPS) with Mosquitto and the WireGuard tunnel.

## Install / start (24/7)

**macOS (LaunchAgent):**
```bash
cp infra/launchd/com.rafa.brain.plist ~/Library/LaunchAgents/
# edit WorkingDirectory in the plist to your checkout path
launchctl load -w ~/Library/LaunchAgents/com.rafa.brain.plist
```
**Linux (systemd):**
```bash
sudo cp infra/systemd/rafa-brain.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now rafa-brain
```
**Broker:**
```bash
bash infra/mosquitto/gen-certs.sh rafa-brain.local
mosquitto_passwd -c infra/mosquitto/passwd rafa-brain   # repeat for rafa-pc, rafa-mobile
mosquitto -c infra/mosquitto/mosquitto.conf
```

## Health checks
- Brain alive: `tail -f /tmp/rafa-brain.log` → heartbeat ticks every 60s.
- Bus status: subscribe `rafa/brain/status` (retained) → should read `up`.
- Watchdog: if the Brain stalls >2 min you get a phone alert (ntfy/Telegram).

## Common operations
| Task | Command |
|---|---|
| Restart Brain (mac) | `launchctl kickstart -k gui/$(id -u)/com.rafa.brain` |
| Restart Brain (linux) | `sudo systemctl restart rafa-brain` |
| View audit trail | `python3 -m brain.memory.viewer` |
| Rotate broker certs | re-run `gen-certs.sh`, redeploy `ca.crt` to clients, restart broker |
| Revoke a device | remove its line from `infra/mosquitto/passwd` + `acl`, restart broker |
| Recover from crash | service manager auto-restarts ≤10s; check logs for the cause |

## Crash / outage recovery
1. Service manager (launchd/systemd) restarts the Brain process automatically.
2. Clients reconnect with exponential backoff (≤30s) and read retained status.
3. In-process sub-services (broker check, STT, TTS) are restarted by the watchdog.
4. If the host itself is down, the watchdog alert won't fire (it's on the host) —
   the *client-side* lost-connection indicator (beagle `offline`) is the signal.

## Secrets
- Live in macOS keychain (`security add-generic-password -s rafa-ANTHROPIC_API_KEY`)
  or `brain/config/.env` (`chmod 600`, gitignored). Never in source/history.
- Rotate by updating the keychain/`.env` and restarting the Brain.

## Spend
- Daily token cap in `RAFA_DAILY_TOKEN_CAP`. At 80% you get an alert (OBS-3);
  at 100% cloud calls are blocked and RAFA says it hit today's limit.
