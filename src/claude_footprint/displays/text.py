"""Formatting helpers shared by the text displays."""

from pathlib import Path

PERIOD_NAMES = {
    "today": "Today", "last_7_days": "Last 7 days", "last_30_days": "Last 30 days", "all_time": "All time",
}
SCALES = {  # factor from the snapshot's base unit, largest first
    "gwp": ((1, "kg"), (1e3, "g"), (1e6, "mg")),
    "energy": ((1, "kWh"), (1e3, "Wh")),
    "water": ((1, "L"), (1e3, "mL")),
    "pe": ((1, "MJ"), (1e3, "kJ")),
    "adpe": ((1e3, "g"), (1e6, "mg"), (1e9, "µg")),
}


def _number(x: float) -> str:
    return f"{x:.0f}" if x >= 100 else f"{x:.1f}" if x >= 10 else f"{x:.2f}"


def _scale(metric: str, value: float):
    return next((s for s in SCALES[metric] if value * s[0] >= 1), SCALES[metric][-1])


def mid(usage: dict, metric: str) -> str:
    value = usage[metric]["mid"]
    if not value:
        return f"0 {SCALES[metric][1][1]}"
    factor, unit = _scale(metric, value)
    return f"{_number(value * factor)} {unit}"


def span(usage: dict, metric: str) -> str:
    low, high = usage[metric]["min"], usage[metric]["max"]
    if not high:
        return mid(usage, metric)
    factor, unit = _scale(metric, high)
    return f"{_number(low * factor)}–{_number(high * factor)} {unit}"


def model_name(model: str) -> str:
    return model.removeprefix("claude-")


def project_path(path: str) -> str:
    home = str(Path.home())
    return "~" + path[len(home):] if path.startswith(home + "/") else path


def table(header: list[str], rows: list[list[str]], left: int = 1) -> str:
    widths = [max(len(r[i]) for r in [header, *rows]) for i in range(len(header))]
    return "\n".join(
        "  ".join(c.ljust(w) if i < left else c.rjust(w) for i, (c, w) in enumerate(zip(r, widths))).rstrip()
        for r in [header, *rows]
    )


def notes(snapshot: dict) -> list[str]:
    out = [f"Rough estimates (EcoLogits, electricity mix {snapshot['electricity_mix']}), not measurements.",
           "Counts output tokens only; input and cache are not modelled."]
    if snapshot["stand_ins"]:
        out.append("Stand-ins: " + ", ".join(
            f"{model_name(m)} → {model_name(p)}" for m, p in snapshot["stand_ins"].items()))
    if snapshot["unestimated_replies"]:
        out.append(f"{snapshot['unestimated_replies']} replies from unknown models are left out of the estimates.")
    return out
