"""passive-pat state layer.

Anchors all state under ``get_hermes_home() / "passive-pat"`` (profile-scoped),
following the hermes-health-apollo plugin pattern:

  * ``events.jsonl``  — the append-only source of truth. One JSON object per
    line, fsync'd on every write. NEVER rewritten in place. W5's board report
    reconciles purely from this file.
  * ``pat.db``        — a SQLite projection of the same events (WAL journal,
    chmod 0600, schema_version-gated). Gives Pat cheap queryable reads; it is a
    *projection*, not a second source of truth.

Public API (what the component modules / workflows call):

  get_hermes_home()                 -> Path     active Hermes profile home
  data_dir()                        -> Path     ~/.hermes/passive-pat
  events_path()                     -> Path     .../events.jsonl
  database_path()                   -> Path     .../pat.db
  initialize()                      -> Path     create dir + db (idempotent)
  append_event(kind, payload)       -> dict     write one event to BOTH stores
  read_events(kind=None, since=None, limit=None) -> list[dict]   from SQLite
  replay_events(kind=None)          -> Iterator[dict]            stream JSONL
  count_events(kind=None, since=None) -> int
  last_event(kind=None)             -> dict | None
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

SCHEMA_VERSION = 1

# Serialise writers within a single process so the JSONL line + the SQLite row
# never interleave with another append. Cross-process safety relies on SQLite's
# own locking (WAL) plus O_APPEND on the JSONL file.
_WRITE_LOCK = threading.Lock()


# --------------------------------------------------------------------------- #
# Paths
# --------------------------------------------------------------------------- #
def get_hermes_home() -> Path:
    """Active Hermes profile home (respects HERMES_HOME and `hermes -p`)."""
    try:
        from hermes_constants import get_hermes_home as _ghh  # type: ignore
        return Path(_ghh())
    except Exception:
        pass
    try:
        from hermes_cli.utils import get_hermes_home as _ghh2  # type: ignore
        return Path(_ghh2())
    except Exception:
        return Path(os.environ.get("HERMES_HOME", Path.home() / ".hermes"))


def data_dir() -> Path:
    return get_hermes_home() / "passive-pat"


def events_path() -> Path:
    return data_dir() / "events.jsonl"


def database_path() -> Path:
    return data_dir() / "pat.db"


# --------------------------------------------------------------------------- #
# Initialisation
# --------------------------------------------------------------------------- #
def _chmod_db_group(db: Path) -> None:
    if os.name == "nt":
        return
    for p in (db, db.with_name(db.name + "-wal"), db.with_name(db.name + "-shm")):
        try:
            if p.exists():
                os.chmod(p, 0o600)
        except OSError:
            pass


def initialize() -> Path:
    """Create the data dir + SQLite projection. Idempotent; safe to call in
    register()."""
    d = data_dir()
    d.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(d, 0o700)
    except OSError:
        pass

    db = database_path()
    with sqlite3.connect(db) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL);
            -- append-only: INSERT only, never UPDATE/DELETE.
            CREATE TABLE IF NOT EXISTS events (
                id      INTEGER PRIMARY KEY AUTOINCREMENT,
                ts      TEXT NOT NULL,
                kind    TEXT NOT NULL,
                payload TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_events_kind ON events(kind);
            CREATE INDEX IF NOT EXISTS idx_events_ts   ON events(ts);
            """
        )
        if conn.execute("SELECT COUNT(*) FROM schema_version").fetchone()[0] == 0:
            conn.execute(
                "INSERT INTO schema_version(version) VALUES (?)", (SCHEMA_VERSION,)
            )
        conn.commit()

    # Touch the JSONL log so it exists from the start.
    ep = events_path()
    if not ep.exists():
        ep.touch()
        if os.name != "nt":
            try:
                os.chmod(ep, 0o600)
            except OSError:
                pass

    _chmod_db_group(db)
    return db


# --------------------------------------------------------------------------- #
# Writes (append-only, durable)
# --------------------------------------------------------------------------- #
def append_event(kind: str, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Append one event to BOTH the JSONL log (fsync'd) and the SQLite events
    table. Returns the written record. This is the only write path; there is no
    update/delete."""
    if payload is None:
        payload = {}
    ts = datetime.now(timezone.utc).isoformat()
    rec = {"ts": ts, "kind": str(kind), "payload": payload}
    line = json.dumps(rec, ensure_ascii=False, default=str)

    with _WRITE_LOCK:
        # 1) durable JSONL append + fsync (the source of truth).
        data_dir().mkdir(parents=True, exist_ok=True)
        with events_path().open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
            fh.flush()
            try:
                os.fsync(fh.fileno())
            except (OSError, ValueError):
                pass

        # 2) best-effort SQLite projection. A projection failure must never lose
        #    the (already-durable) event, so swallow + record nothing.
        try:
            with sqlite3.connect(database_path()) as conn:
                conn.execute("PRAGMA journal_mode=WAL")
                conn.execute(
                    "INSERT INTO events(ts, kind, payload) VALUES (?, ?, ?)",
                    (ts, kind, json.dumps(payload, ensure_ascii=False, default=str)),
                )
                conn.commit()
        except sqlite3.Error:
            pass

    return rec


# --------------------------------------------------------------------------- #
# Reads
# --------------------------------------------------------------------------- #
def read_events(
    kind: Optional[str] = None,
    since: Optional[str] = None,
    limit: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Read events from the SQLite projection (fast path), newest constraints
    applied. ``since`` is an ISO timestamp (inclusive lower bound). Each row is
    returned as {"id", "ts", "kind", "payload"} with payload decoded to a dict.
    Falls back to a JSONL replay if SQLite is unavailable."""
    try:
        clauses: List[str] = []
        params: List[Any] = []
        if kind is not None:
            clauses.append("kind = ?")
            params.append(kind)
        if since is not None:
            clauses.append("ts >= ?")
            params.append(since)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        sql = f"SELECT id, ts, kind, payload FROM events{where} ORDER BY id ASC"
        if limit is not None:
            sql += " LIMIT ?"
            params.append(int(limit))
        with sqlite3.connect(database_path()) as conn:
            rows = conn.execute(sql, params).fetchall()
        out: List[Dict[str, Any]] = []
        for rid, ts, k, payload in rows:
            try:
                decoded = json.loads(payload)
            except (json.JSONDecodeError, TypeError):
                decoded = {"_raw": payload}
            out.append({"id": rid, "ts": ts, "kind": k, "payload": decoded})
        return out
    except sqlite3.Error:
        # Projection unavailable — reconstruct from the source of truth.
        out = [e for e in replay_events(kind=kind) if since is None or e.get("ts", "") >= since]
        if limit is not None:
            out = out[: int(limit)]
        return out


def replay_events(kind: Optional[str] = None) -> Iterator[Dict[str, Any]]:
    """Stream events straight from the append-only JSONL (the source of truth).
    Use this for W5's board report so it reconciles from events.jsonl alone.
    Malformed lines are skipped."""
    ep = events_path()
    if not ep.exists():
        return
    with ep.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if kind is None or rec.get("kind") == kind:
                yield rec


def count_events(kind: Optional[str] = None, since: Optional[str] = None) -> int:
    try:
        clauses: List[str] = []
        params: List[Any] = []
        if kind is not None:
            clauses.append("kind = ?")
            params.append(kind)
        if since is not None:
            clauses.append("ts >= ?")
            params.append(since)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        with sqlite3.connect(database_path()) as conn:
            return int(conn.execute(f"SELECT COUNT(*) FROM events{where}", params).fetchone()[0])
    except sqlite3.Error:
        return sum(
            1
            for e in replay_events(kind=kind)
            if since is None or e.get("ts", "") >= since
        )


def last_event(kind: Optional[str] = None) -> Optional[Dict[str, Any]]:
    rows = read_events(kind=kind)
    return rows[-1] if rows else None
