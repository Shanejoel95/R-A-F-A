"""Audit-log viewer (OBS-2).

Reads the SQLite audit store and prints a readable transaction + event trail.
The polished log viewer lives in the desktop client (deferred); this is the
runnable CLI version for operators (see docs/RUNBOOK.md).

    python3 -m brain.memory.viewer [--db rafa.db] [--limit 20]
"""

from __future__ import annotations

import argparse
import datetime
import sqlite3


def _ts(ms: int) -> str:
    return datetime.datetime.fromtimestamp(ms / 1000).strftime("%Y-%m-%d %H:%M:%S")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="rafa.db")
    ap.add_argument("--limit", type=int, default=20)
    args = ap.parse_args()

    try:
        conn = sqlite3.connect(args.db)
    except sqlite3.Error as exc:
        print(f"cannot open {args.db}: {exc}")
        return

    print(f"=== Transactions (latest {args.limit}) ===")
    try:
        rows = conn.execute(
            "SELECT ts, device, tier, decision, intent, transcript "
            "FROM transactions ORDER BY ts DESC, rowid DESC LIMIT ?", (args.limit,)
        ).fetchall()
    except sqlite3.Error:
        rows = []
    for ts, device, tier, decision, intent, transcript in rows:
        print(f"{_ts(ts)}  [{device:6s}] {tier:4s} {decision:9s} "
              f"{intent or '-':14s} \"{transcript[:48]}\"")

    print(f"\n=== Audit events (latest {args.limit}) ===")
    try:
        events = conn.execute(
            "SELECT ts, event, data FROM audit_log ORDER BY seq DESC LIMIT ?",
            (args.limit,)
        ).fetchall()
    except sqlite3.Error:
        events = []
    for ts, event, data in events:
        print(f"{_ts(ts)}  {event:14s} {data[:70]}")

    conn.close()


if __name__ == "__main__":
    main()
