# Mosquitto (MQTT broker) — Phase 2

TLS + per-client username/password + ACL. The Brain and clients connect here;
the broker is **never exposed to the internet** (SEC-1) — off-LAN access is via
WireGuard/Tailscale only (Phase 4).

Topics (TRD §7.1): `rafa/<device>/utterance`, `rafa/brain/response`,
`rafa/approval/request`, `rafa/approval/result`, `rafa/brain/status` (retained),
`rafa/<device>/heartbeat`.

## Setup (Phase 2)

```bash
brew install mosquitto                       # macOS
# config: mosquitto.conf -> require_certificate, password_file, acl_file
# certs:  generate a local CA + broker cert into ./certs/ (gitignored)
mosquitto_passwd -c ./passwd rafa-pc
```

Put `mosquitto.conf`, `acl`, and `certs/` in this directory.
