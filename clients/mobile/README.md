# RAFA Mobile Client (React Native)

The **trust anchor** for T3 actions: receives mobile man-in-the-middle approval
requests and renders Approve/Deny cards, plus voice-in and the beagle avatar.
Not yet scaffolded — run the generator yourself:

```bash
# Prereqs: Node 20+, Xcode (iOS) / Android Studio (Android)
cd clients/mobile
npx @react-native-community/cli init RafaMobile --directory .
npm install rive-react-native        # same rafa-beagle.riv as desktop
```

## What goes here (RAFA-Implementation-Plan §4–§5)

- `src/approval/` — Approve/Deny cards (the MITM UI). Each card shows the
  plain-language summary from `rafa/approval/request` and a one-tap action that
  returns `approved`/`denied` for the signed, single-use `request_id`.
- `src/voice/` — wake word + Vosk on-device STT (Phase 3, full remote voice).
- `src/BeagleAvatar.tsx` — mirrors the desktop avatar states; shows
  `awaiting_approval` / `success` / `denied` driven by approval events.

Approvals reach the phone via the Telegram bot (Phase 2) or ntfy (Phase 4),
working even when the app is backgrounded.
