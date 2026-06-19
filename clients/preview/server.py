"""Zero-dependency live preview of the RAFA beagle avatar.

Serves clients/preview/beagle.html and streams beagle state changes to it over
Server-Sent Events (stdlib only — no websocket/Flask). The states come from the
real brain.beagle.BeagleController via its sink, so what you see on screen is
exactly what the pipeline would push to the Tauri/RN clients.

    python3 -m clients.preview.server          # demo: cycles through every state
    python3 -m clients.preview.server --port 8770

Then open http://localhost:8765 . This is the Phase-1 placeholder avatar; the
final art is the Rive `.riv` asset (RAFA-Implementation-Plan §1.2).
"""

from __future__ import annotations

import argparse
import json
import math
import queue
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from brain.beagle import BeagleController, BeagleState

_HTML = (Path(__file__).parent / "beagle.html").read_text()

# Each connected browser gets a queue; the sink fans state out to all of them.
_subscribers: "set[queue.Queue]" = set()
_sub_lock = threading.Lock()
_last_payload = json.dumps({"state": "sleeping", "amplitude": 0.0})


def _broadcast(state: BeagleState, amplitude: float = 0.0) -> None:
    global _last_payload
    _last_payload = json.dumps({"state": state.value, "amplitude": round(amplitude, 3)})
    with _sub_lock:
        for q in list(_subscribers):
            q.put(_last_payload)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # quiet the default request logging
        pass

    def do_GET(self):
        if self.path.startswith("/events"):
            return self._stream_events()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(_HTML.encode())

    def _stream_events(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        q: "queue.Queue" = queue.Queue()
        with _sub_lock:
            _subscribers.add(q)
        try:
            self.wfile.write(f"data: {_last_payload}\n\n".encode())  # current state on connect
            self.wfile.flush()
            while True:
                try:
                    payload = q.get(timeout=15)
                    self.wfile.write(f"data: {payload}\n\n".encode())
                except queue.Empty:
                    self.wfile.write(b": keepalive\n\n")  # comment frame
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            with _sub_lock:
                _subscribers.discard(q)


def _demo_loop(beagle: BeagleController) -> None:
    """Walk the avatar through a realistic pipeline cycle, forever."""
    time.sleep(1.0)
    while True:
        beagle.set(BeagleState.SLEEPING); time.sleep(2.0)
        beagle.set(BeagleState.LISTENING); time.sleep(2.2)
        beagle.set(BeagleState.THINKING); time.sleep(2.0)
        # speaking: animate the mouth via amplitude for ~3s
        t0 = time.time()
        while time.time() - t0 < 3.0:
            amp = (math.sin((time.time() - t0) * 12) + 1) / 2  # 0..1 wobble
            beagle.set(BeagleState.SPEAKING, amp)
            time.sleep(0.05)
        beagle.set(BeagleState.SUCCESS); time.sleep(1.8)
        # a T3 cycle: ask the phone, then deny
        beagle.set(BeagleState.THINKING); time.sleep(1.2)
        beagle.set(BeagleState.AWAITING_APPROVAL); time.sleep(3.0)
        beagle.set(BeagleState.DENIED); time.sleep(1.8)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-demo", action="store_true",
                        help="serve the page but don't auto-cycle states")
    args = parser.parse_args()

    beagle = BeagleController(sink=_broadcast)
    if not args.no_demo:
        threading.Thread(target=_demo_loop, args=(beagle,), daemon=True).start()

    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"🐾 RAFA beagle preview → http://localhost:{args.port}  (Ctrl-C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped.")


if __name__ == "__main__":
    main()
