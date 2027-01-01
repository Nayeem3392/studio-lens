"""Local history: analysis metadata only. Videos are never stored."""
from __future__ import annotations

import json
import os
import sqlite3
import time
from pathlib import Path

DATA_DIR = Path(os.environ.get("STUDIO_LENS_DATA_DIR", Path(__file__).resolve().parent.parent / "data"))


def _db() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DATA_DIR / "history.db")
    conn.execute("""CREATE TABLE IF NOT EXISTS analyses(
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, created REAL, summary TEXT)""")
    return conn


def save(name: str, summary: dict) -> int:
    with _db() as conn:
        cur = conn.execute("INSERT INTO analyses(name, created, summary) VALUES(?,?,?)",
                           (name, time.time(), json.dumps(summary)))
        return int(cur.lastrowid)


def list_history(limit: int = 30) -> list[dict]:
    with _db() as conn:
        rows = conn.execute("SELECT id, name, created, summary FROM analyses ORDER BY id DESC LIMIT ?",
                            (limit,)).fetchall()
    return [{"id": r[0], "name": r[1], "created": r[2], "summary": json.loads(r[3])} for r in rows]


def delete(item_id: int) -> bool:
    with _db() as conn:
        return conn.execute("DELETE FROM analyses WHERE id=?", (item_id,)).rowcount > 0
