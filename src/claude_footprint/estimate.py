"""Estimates from the EcoLogits library. Everything is computed locally."""

import json
import re
import sqlite3
from importlib.metadata import version

REVISION = 2  # raise when a code change should redo existing estimates
METRICS = ("gwp", "energy", "water", "pe", "adpe")  # column prefixes in the ledger


def _parse(model: str):
    m = re.match(r"claude-([a-z]+)-(\d+)(?:-(\d{1,2})(?!\d))?", model)
    return (m[1], (int(m[2]), int(m[3] or 0))) if m else None


def pick_model(model: str, known: set[str], overrides: dict[str, str]) -> str | None:
    """The model itself if EcoLogits knows it, else the closest version in its family."""
    if model in overrides:
        return overrides[model]
    if model in known:
        return model
    if not (parsed := _parse(model)):
        return None
    family, ver = parsed
    versions = sorted((p[1], k) for k in known if (p := _parse(k)) and p[0] == family)
    older = [k for v, k in versions if v <= ver]
    if older:
        return older[-1]
    return versions[0][1] if versions else None


def update(db: sqlite3.Connection, zone: str, overrides: dict[str, str]) -> None:
    """Estimate replies that are new, or were estimated with other settings."""
    method = json.dumps([REVISION, version("ecologits"), zone, overrides], sort_keys=True)
    rows = db.execute(
        "SELECT id, model, output_tokens FROM replies WHERE method IS NOT ?", (method,)
    ).fetchall()
    if not rows:
        return

    # Imported late: it is slow, and most widget refreshes have nothing to estimate.
    import logging

    from ecologits.electricity_mix_repository import electricity_mixes
    from ecologits.estimations import text_impacts
    from ecologits.model_repository import models

    logging.getLogger("ecologits").setLevel(logging.ERROR)
    if electricity_mixes.find_electricity_mix(zone=zone) is None:
        raise ValueError(f"EcoLogits has no electricity mix for zone {zone!r}")
    known = {m.name for m in models.list_models() if m.provider.value == "anthropic"}
    for target in overrides.values():
        if target not in known:
            raise ValueError(f"EcoLogits does not know the stand-in model {target!r}")

    cache = {}
    updates = []
    for row in rows:
        key = (row["model"], row["output_tokens"])
        if key not in cache:
            proxy = pick_model(row["model"], known, overrides)
            values = [None] * (2 * len(METRICS))
            if proxy:
                r = text_impacts(f"anthropic/{proxy}", 0, row["output_tokens"], datacenter_location=zone)
                if r.errors:
                    raise ValueError(str(r.errors[0]))
                values = []
                for impact in (r.gwp, r.energy, r.wcf, r.pe, r.adpe):
                    v = impact.value
                    values += [getattr(v, "min", v), getattr(v, "max", v)]
            cache[key] = [method, proxy, *values]
        updates.append((*cache[key], row["id"]))
    columns = ", ".join(f"{m}_min = ?, {m}_max = ?" for m in METRICS)
    with db:
        db.executemany(f"UPDATE replies SET method = ?, proxy = ?, {columns} WHERE id = ?", updates)
