"""Append-only record of drafts and judge decisions."""
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS log (id INTEGER PRIMARY KEY, at TEXT NOT NULL, case_id TEXT NOT NULL,
  type TEXT NOT NULL, body TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS no_update BEFORE UPDATE ON log BEGIN SELECT RAISE(ABORT, 'log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS no_delete BEFORE DELETE ON log BEGIN SELECT RAISE(ABORT, 'log is append-only'); END;
"""


def connect():
    db = sqlite3.connect(os.environ.get("DESK_DB", "desk.db"))
    db.executescript(SCHEMA)
    return db


def add(case_id, type, body):
    with closing(connect()) as db, db:
        at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        db.execute("INSERT INTO log (at, case_id, type, body) VALUES (?,?,?,?)", (at, case_id, type, json.dumps(body)))


def entries(case_id):
    with closing(connect()) as db:
        rows = db.execute("SELECT at, type, body FROM log WHERE case_id=? ORDER BY id", (case_id,)).fetchall()
    return [{"at": a, "type": t, "body": json.loads(b)} for a, t, b in rows]
