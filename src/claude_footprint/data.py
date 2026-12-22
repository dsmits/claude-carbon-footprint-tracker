"""The data side: refresh the ledger and summarise it as one plain dict.

`snapshot()` is the only thing displays see. It is JSON-serialisable, uses fixed
base units (see UNITS) and contains no formatting. `claude-footprint json` prints it.
"""

import os
import re
import sqlite3
import tomllib
from datetime import date, datetime, timedelta
from pathlib import Path

from . import estimate, ledger

HOME = Path.home()
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or HOME / ".config") / "claude-carbon-footprint/config.toml"
DATABASE = Path(os.environ.get("XDG_DATA_HOME") or HOME / ".local/share") / "claude-carbon-footprint/ledger.db"
PROJECTS = Path(os.environ.get("CLAUDE_CONFIG_DIR") or HOME / ".claude") / "projects"

SCHEMA_VERSION = 1  # raise when a change would break existing displays
UNITS = {"gwp": "kgCO2eq", "energy": "kWh", "water": "L", "pe": "MJ", "adpe": "kgSbeq"}
TOKENS = ("input_tokens", "cache_write_tokens", "cache_read_tokens", "output_tokens")

DAY = "date(ts, 'unixepoch', 'localtime')"
DIMENSIONS = {  # what usage can be grouped by, in local time
    "hour": "strftime('%H', ts, 'unixepoch', 'localtime')",  # hour of the day, 00-23
    "day": DAY,
    "week": "strftime('%G-W%V', ts, 'unixepoch', 'localtime')",  # ISO week
    "month": "strftime('%Y-%m', ts, 'unixepoch', 'localtime')",
    "year": "strftime('%Y', ts, 'unixepoch', 'localtime')",
    "model": "model",
    "project": "project",
    "session": "session",
    "agent": "iif(sidechain, 'subagent', 'main')",
}
TIME_DIMENSIONS = ("hour", "day", "week", "month", "year")
PERIODS = {
    "today": f"{DAY} = date('now', 'localtime')",
    "last_7_days": f"{DAY} > date('now', 'localtime', '-7 days')",
    "last_30_days": f"{DAY} > date('now', 'localtime', '-30 days')",
    "all_time": "1",
}
SUMS = ", ".join(
    ["count(*) AS replies"]
    + [f"coalesce(sum({t}), 0) AS {t}" for t in TOKENS]
    + [f"coalesce(sum({m}_{end}), 0) AS {m}_{end}" for m in UNITS for end in ("min", "max")]
)


def _usage(row: sqlite3.Row) -> dict:
    out = {key: row[key] for key in ("replies", *TOKENS)}
    for m in UNITS:
        low, high = row[f"{m}_min"], row[f"{m}_max"]
        out[m] = {"min": low, "mid": (low + high) / 2, "max": high}
    return out


def aggregate(db: sqlite3.Connection, by: list[str], where: str = "1", params: tuple = ()) -> list[dict]:
    """Usage grouped by any combination of DIMENSIONS.

    Rows are in time order if a time dimension is involved, else largest footprint first.
    """
    if unknown := [d for d in by if d not in DIMENSIONS]:
        raise ValueError(f"cannot group by {', '.join(unknown)}; choose from {', '.join(DIMENSIONS)}")
    columns = ", ".join(f'{DIMENSIONS[d]} AS "by_{d}"' for d in by)
    group = ", ".join(str(i + 1) for i in range(len(by)))
    order = [f'"by_{d}"' for d in by if d in TIME_DIMENSIONS] + ["gwp_max DESC", group]
    rows = db.execute(
        f"SELECT {columns}, {SUMS} FROM replies WHERE {where} GROUP BY {group} ORDER BY {', '.join(order)}", params)
    return [{**{d: r[f"by_{d}"] for d in by}, **_usage(r)} for r in rows]


def _day(text: str) -> str:
    """'2026-12-01', or '7d' for the last 7 days including today."""
    if m := re.fullmatch(r"(\d+)d", text):
        return (date.today() - timedelta(days=int(m[1]) - 1)).isoformat()
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        raise ValueError(f"{text!r} is not a date like 2026-12-01 or a number of days like 7d") from None


def query(db: sqlite3.Connection, by: list[str], since: str | None = None, until: str | None = None,
          model: str | None = None, project: str | None = None) -> dict:
    """The "query" part of a snapshot. Dates are inclusive; model and project match part of the name."""
    conditions = [("{} >= ?", DAY, since and _day(since)), ("{} <= ?", DAY, until and _day(until)),
                  ("instr(lower({}), lower(?))", "model", model), ("instr(lower({}), lower(?))", "project", project)]
    used = [(c.format(column), value) for c, column, value in conditions if value]
    where, params = " AND ".join(c for c, _ in used) or "1", tuple(v for _, v in used)
    return {
        "by": by,
        "filters": {"since": since, "until": until, "model": model, "project": project},
        "groups": aggregate(db, by, where, params),
        "total": _usage(db.execute(f"SELECT {SUMS} FROM replies WHERE {where}", params).fetchone()),
    }


def snapshot(db: sqlite3.Connection, zone: str, query_args: dict | None = None) -> dict:
    out = {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "electricity_mix": zone,
        "units": UNITS,
        "periods": {
            name: {
                **_usage(db.execute(f"SELECT {SUMS} FROM replies WHERE {where}").fetchone()),
                "models": aggregate(db, ["model"], where),
                "projects": aggregate(db, ["project"], where),
            }
            for name, where in PERIODS.items()
        },
        "days": aggregate(db, ["day"]),
        "stand_ins": {
            r["model"]: r["proxy"]
            for r in db.execute(
                "SELECT DISTINCT model, proxy FROM replies WHERE proxy != model ORDER BY model")
        },
        "unestimated_replies": db.execute("SELECT count(*) FROM replies WHERE proxy IS NULL").fetchone()[0],
    }
    if query_args:
        out["query"] = query(db, **query_args)
    return out


def load_config() -> dict:
    return tomllib.loads(CONFIG.read_text()) if CONFIG.exists() else {}


def refresh(config: dict, query_args: dict | None = None) -> dict:
    """Pick up new usage, estimate it, and return the current snapshot."""
    zone = config.get("zone", "WOR")
    db = ledger.connect(DATABASE)
    try:
        ledger.ingest(db, PROJECTS)
        estimate.update(db, zone, config.get("models", {}))
        return snapshot(db, zone, query_args)
    finally:
        db.close()
