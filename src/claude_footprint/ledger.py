"""SQLite ledger of Claude Code replies, filled incrementally from transcripts.

Claude Code deletes old transcripts, so the ledger is the only long-term record.
It stores raw token counts next to the estimates, so estimates can be redone.
"""

import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS replies (
    id TEXT PRIMARY KEY,
    ts INTEGER NOT NULL,
    project TEXT NOT NULL,
    session TEXT,
    sidechain INTEGER NOT NULL,
    model TEXT NOT NULL,
    input_tokens INTEGER NOT NULL,
    cache_write_tokens INTEGER NOT NULL,
    cache_read_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    method TEXT,       -- settings the estimate was made with; NULL = not estimated yet
    proxy TEXT,        -- EcoLogits model used; NULL = no estimate possible
    gwp_min REAL, gwp_max REAL,        -- kgCO2eq
    energy_min REAL, energy_max REAL,  -- kWh
    water_min REAL, water_max REAL,    -- L
    pe_min REAL, pe_max REAL,          -- MJ
    adpe_min REAL, adpe_max REAL       -- kgSbeq
);
CREATE INDEX IF NOT EXISTS replies_ts ON replies (ts);
CREATE TABLE IF NOT EXISTS files (path TEXT PRIMARY KEY, offset INTEGER NOT NULL, project TEXT);
"""


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Waybar may start one process per monitor, so wait for locks.
    db = sqlite3.connect(path, timeout=30)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    return db


def _slug(cwd: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "-", cwd)


def _reply(line: bytes):
    """Return (message id, record) for a line that reports usage, else None."""
    if b'"usage"' not in line:
        return None
    try:
        rec = json.loads(line)
    except ValueError:
        return None
    if not isinstance(rec, dict) or rec.get("type") != "assistant":
        return None
    msg = rec.get("message") or {}
    if not msg.get("usage") or not msg.get("id") or msg.get("model") in (None, "<synthetic>"):
        return None
    return msg["id"], rec


def ingest(db: sqlite3.Connection, projects_dir: Path) -> int:
    """Read what was appended to the transcripts since last time. Returns new replies."""
    db.execute("BEGIN IMMEDIATE")
    with db:
        before = db.execute("SELECT count(*) FROM replies").fetchone()[0]
        seen = {r["path"]: r for r in db.execute("SELECT * FROM files")}
        found = []
        for path in projects_dir.glob("*/**/*.jsonl"):
            try:
                stat = path.stat()
            except FileNotFoundError:
                continue
            found.append((stat.st_mtime, stat.st_size, path))
        # Oldest first: a resumed session repeats earlier replies, which belong to the original.
        for _, size, path in sorted(found):
            old = seen.get(str(path))
            offset, project = (old["offset"], old["project"]) if old else (0, None)
            if size == offset:
                continue
            if size < offset:
                offset = 0
            offset, project = _ingest_file(db, path, offset, project, projects_dir)
            db.execute("INSERT OR REPLACE INTO files VALUES (?, ?, ?)", (str(path), offset, project))
        return db.execute("SELECT count(*) FROM replies").fetchone()[0] - before


def _ingest_file(db, path: Path, offset: int, project: str | None, projects_dir: Path):
    dirname = path.relative_to(projects_dir).parts[0]
    with path.open("rb") as f:
        f.seek(offset)
        for line in f:
            if not line.endswith(b"\n"):
                break  # still being written; read it next time
            offset += len(line)
            hit = _reply(line)
            if not hit:
                continue
            msg_id, rec = hit
            cwd = rec.get("cwd") or ""
            if project is None and _slug(cwd) == dirname:
                project = cwd  # the directory name is lossy; prefer the real path
            msg, u = rec["message"], rec["message"]["usage"]
            db.execute(
                """INSERT INTO replies (id, ts, project, session, sidechain, model,
                       input_tokens, cache_write_tokens, cache_read_tokens, output_tokens)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT (id) DO UPDATE SET output_tokens = excluded.output_tokens, method = NULL
                   WHERE excluded.output_tokens > output_tokens""",
                (
                    msg_id,
                    int(datetime.fromisoformat(rec["timestamp"]).timestamp()),
                    project or dirname,
                    rec.get("sessionId"),
                    bool(rec.get("isSidechain")),
                    msg["model"],
                    u.get("input_tokens") or 0,
                    u.get("cache_creation_input_tokens") or 0,
                    u.get("cache_read_input_tokens") or 0,
                    u.get("output_tokens") or 0,
                ),
            )
    return offset, project
