"""MQTT bus wrapper + topic contracts (TRD §7.1).

Thin layer over paho-mqtt so the Brain and clients speak the exact topics and
JSON payloads the TRD specifies. paho is imported lazily so this module loads on
a bare install; the BrainService is tested against a fake bus with the same API.

Topics:
  rafa/<device>/utterance   client -> brain   {txn_id, device, transcript, ts}
  rafa/brain/response       brain  -> client   {txn_id, speak, display, status}
  rafa/brain/status         brain  -> all       {state, ts}   (retained)
  rafa/<device>/heartbeat   client <-> brain   {device, ts}
"""

from __future__ import annotations

import json
import logging
import time
from typing import Callable

log = logging.getLogger("rafa.bus")

UTTERANCE = "rafa/+/utterance"          # subscription wildcard
RESPONSE = "rafa/brain/response"
STATUS = "rafa/brain/status"


def utterance_topic(device: str) -> str:
    return f"rafa/{device}/utterance"


def _now_ms() -> int:
    return int(time.time() * 1000)


class MqttBus:
    """Brain-side bus: subscribe to utterances, publish responses + status.

    `client` may be injected (a paho client or a fake). If omitted, a real paho
    client is built from the given host/port with TLS expected at the broker
    (configured in infra/mosquitto). Auth is passed through to paho.
    """

    def __init__(self, client=None, *, host: str = "localhost", port: int = 8883,
                 username: str | None = None, password: str | None = None,
                 tls: bool = True):
        self._on_utterance: Callable[[dict], None] | None = None
        if client is not None:
            self._client = client
            self._owns_client = False
            return
        try:
            import paho.mqtt.client as mqtt
        except ImportError as exc:  # pragma: no cover - P2 dependency
            raise RuntimeError("paho-mqtt not installed (pip install paho-mqtt)") from exc
        self._client = mqtt.Client()
        self._owns_client = True
        if username:
            self._client.username_pw_set(username, password)
        if tls:
            self._client.tls_set()
        self._client.on_message = self._dispatch
        self._client.on_connect = self._on_connect
        # Exponential backoff reconnect, capped at 30s (FR-11 / NFR-R3). paho's
        # loop_start() auto-reconnects after a drop using this schedule.
        self._client.reconnect_delay_set(min_delay=1, max_delay=30)
        self._host, self._port = host, port

    # --- lifecycle ---------------------------------------------------------

    def start(self, on_utterance: Callable[[dict], None]) -> None:
        self._on_utterance = on_utterance
        if self._owns_client:
            self._client.connect(self._host, self._port)
            self._client.subscribe(UTTERANCE)
            self.publish_status("up")
            self._client.loop_start()
        else:
            # Fake/injected client: register our handler so tests can feed messages.
            self._client.on_message = self._dispatch
            if hasattr(self._client, "subscribe"):
                self._client.subscribe(UTTERANCE)
            self.publish_status("up")

    def _on_connect(self, client, userdata, flags, rc) -> None:
        # Re-subscribe + re-assert status on every (re)connect so a dropped link
        # recovers without manual action (NFR-R4).
        client.subscribe(UTTERANCE)
        self.publish_status("up")
        log.info("bus connected (rc=%s); subscriptions restored", rc)

    def stop(self) -> None:
        self.publish_status("down")
        if self._owns_client:
            self._client.loop_stop()
            self._client.disconnect()

    # --- publish -----------------------------------------------------------

    def publish_response(self, txn_id: str, speak: str, display: str = "",
                         status: str = "ok") -> None:
        payload = {"txn_id": txn_id, "speak": speak, "display": display or speak,
                   "status": status}
        self._client.publish(RESPONSE, json.dumps(payload))

    def publish_status(self, state: str) -> None:
        """Retained so a reconnecting client gets last-known state instantly (NFR-R4)."""
        self._client.publish(STATUS, json.dumps({"state": state, "ts": _now_ms()}),
                             retain=True)

    # --- receive -----------------------------------------------------------

    def _dispatch(self, client, userdata, message) -> None:
        try:
            payload = json.loads(message.payload)
        except (ValueError, TypeError):
            log.warning("dropping non-JSON message on %s", getattr(message, "topic", "?"))
            return
        if self._on_utterance is not None:
            self._on_utterance(payload)
