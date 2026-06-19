# Remote access — Phase 4

WireGuard or Tailscale so the phone reaches the Brain off-LAN with **no inbound
internet port** opened on the broker/Brain (SEC-1 / SEC-4).

- Tailscale: simplest — install on the Brain host and the phone, join one tailnet.
- WireGuard: put the tunnel config here; Brain host is a peer, phone is a peer.

Verify (Phase 4 acceptance): an external port scan of your public IP is clean;
direct internet reach to the broker fails; the tunnel succeeds.
