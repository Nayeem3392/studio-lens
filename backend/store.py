"""Local history: analysis metadata only. Videos are never stored.

Summaries live in a small SQLite file under ``data/`` (override with the
``STUDIO_LENS_DATA_DIR`` environment variable, which the tests use).
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from typing import Any

DATA_DIR = Path(os.environ.get(
    "STUDIO_LENS_DATA_DIR",
    Path(__file__).resolve().parent.parent / "data",
))
MAX_HISTORY_LIMIT = 200


def _db() -> sqlite3.Connection:
    """Open the history database, creating the table on first use."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DATA_DIR / "history.db")
    conn.execute("""CREATE TABLE IF NOT EXISTS analyses(
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, created REAL, summary TEXT)""")
    return conn


def save(name: str, summary: dict[str, Any]) -> int:
    """Store one analysis summary; return its history id."""
    with closing(_db()) as conn, conn:
        cur = conn.execute(
            "INSERT INTO analyses(name, created, summary) VALUES(?,?,?)",
            (name, time.time(), json.dumps(summary)),
        )
        return int(cur.lastrowid)


def list_history(limit: int = 30) -> list[dict[str, Any]]:
    """Return the most recent summaries, newest first (limit is clamped)."""
    limit = max(1, min(int(limit), MAX_HISTORY_LIMIT))
    with closing(_db()) as conn:
        rows = conn.execute(
            "SELECT id, name, created, summary FROM analyses ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [
        {"id": r[0], "name": r[1], "created": r[2], "summary": json.loads(r[3])}
        for r in rows
    ]


def delete(item_id: int) -> bool:
    """Delete one history entry; True if a row was actually removed."""
    with closing(_db()) as conn, conn:
        return conn.execute("DELETE FROM analyses WHERE id=?", (item_id,)).rowcount > 0
