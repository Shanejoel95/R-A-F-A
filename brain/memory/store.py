"""Memory & audit store (TRD §6.1, FR-13 / OBS-*).

SQLite-backed. transactions = one row per request lifecycle; approvals = T3
records; audit_log = append-only event trail. Schema matches the TRD verbatim.
Stdlib `sqlite3` only.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Optional

_SCHEMA = """
CREATE TABLE IF NOT EXISTS transactions (
  id           TEXT PRIMARY KEY,
  ts           INTEGER NOT NULL,
  device       TEXT NOT NULL,
  transcript   TEXT NOT NULL,
  intent       TEXT,
  plan_json    TEXT,
  tier         TEXT NOT NULL,
  decision     TEXT NOT NULL,
  result_json  TEXT,
  llm_route    TEXT,
  cost_tokens  INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS approvals (
  request_id   TEXT PRIMARY KEY,
  txn_id       TEXT NOT NULL,
  summary      TEXT NOT NULL,
  created_ts   INTEGER NOT NULL,
  ttl_ms       INTEGER NOT NULL,
  status       TEXT NOT NULL,
  resolved_ts  INTEGER,
  FOREIGN KEY (txn_id) REFERENCES transactions(id)
);
CREATE TABLE IF NOT EXISTS audit_log (
  seq    INTEGER PRIMARY KEY AUTOINCREMENT,
  ts     INTEGER NOT NULL,
  event  TEXT NOT NULL,
  data   TEXT NOT NULL
);
"""


def _now_ms() -> int:
    return int(time.time() * 1000)


class MemoryStore:
    def __init__(self, db_path: str = "rafa.db"):
        self._path = db_path
        # check_same_thread=False + a lock: approvals are resolved on the gateway
        # poller thread while the orchestrator runs on the main thread (TRD §7.2).
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._lock = threading.Lock()
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    def record_transaction(self, *, device: str, transcript: str, tier: str,
                           decision: str, intent: Optional[str] = None,
                           plan: Optional[dict] = None, result: Optional[dict] = None,
                           llm_route: Optional[str] = None, cost_tokens: int = 0,
                           txn_id: Optional[str] = None) -> str:
        # txn_id may be supplied so a T3 approval can reference the transaction
        # it gates before the final decision is known (TRD §6.1 FK).
        txn_id = txn_id or str(uuid.uuid4())
        with self._lock:
            self._conn.execute(
                "INSERT INTO transactions "
                "(id, ts, device, transcript, intent, plan_json, tier, decision, "
                " result_json, llm_route, cost_tokens) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (txn_id, _now_ms(), device, transcript, intent,
                 json.dumps(plan) if plan else None, tier, decision,
                 json.dumps(result) if result else None, llm_route, cost_tokens),
            )
            self._conn.commit()
        return txn_id

    def update_transaction_outcome(self, txn_id: str, *, decision: str,
                                   result: Optional[dict] = None) -> None:
        """Finalize a transaction once its T3 approval resolves."""
        with self._lock:
            self._conn.execute(
                "UPDATE transactions SET decision=?, result_json=? WHERE id=?",
                (decision, json.dumps(result) if result else None, txn_id),
            )
            self._conn.commit()

    def record_approval(self, *, request_id: str, txn_id: str, summary: str,
                        ttl_ms: int) -> None:
        """Persist a pending T3 approval (TRD §6.1 approvals table)."""
        with self._lock:
            self._conn.execute(
                "INSERT INTO approvals "
                "(request_id, txn_id, summary, created_ts, ttl_ms, status) "
                "VALUES (?,?,?,?,?,'pending')",
                (request_id, txn_id, summary, _now_ms(), ttl_ms),
            )
            self._conn.commit()

    def update_approval_status(self, request_id: str, status: str) -> None:
        """Advance an approval through its state machine (TRD §8)."""
        with self._lock:
            self._conn.execute(
                "UPDATE approvals SET status=?, resolved_ts=? WHERE request_id=?",
                (status, _now_ms(), request_id),
            )
            self._conn.commit()

    def approval_status(self, request_id: str) -> Optional[str]:
        with self._lock:
            row = self._conn.execute(
                "SELECT status FROM approvals WHERE request_id=?", (request_id,)
            ).fetchone()
        return row[0] if row else None

    def audit(self, event: str, data: dict) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO audit_log (ts, event, data) VALUES (?,?,?)",
                (_now_ms(), event, json.dumps(data)),
            )
            self._conn.commit()

    def recent_turns(self, limit: int = 5, device: Optional[str] = None) -> list:
        """Most-recent (transcript, intent) pairs for multi-turn context (P3).

        Returned oldest-first so they read as a conversation. Used to let RAFA
        'continue what we were doing' (PRD §10).
        """
        sql = "SELECT transcript, intent FROM transactions"
        params: tuple = ()
        if device:
            sql += " WHERE device=?"
            params = (device,)
        # rowid breaks ties when several rows share a millisecond timestamp.
        sql += " ORDER BY ts DESC, rowid DESC LIMIT ?"
        params = params + (limit,)
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        return [{"transcript": t, "intent": i} for t, i in reversed(rows)]

    def close(self) -> None:
        self._conn.close()
