"""JSON for a Waybar custom module: one CO₂ total in the bar, the rest in the tooltip.

Option: period = which total the bar shows (a key of snapshot["periods"], default "today").
"""

import json
from html import escape
from pathlib import Path

from .text import PERIOD_NAMES, mid, model_name, notes, span, table

TOP = 5


def render(snapshot: dict, options: dict) -> str:
    periods = snapshot["periods"]
    period = options.get("period", "today")
    if period not in periods:
        raise ValueError(f"unknown period {period!r}; choose from {', '.join(periods)}")
    month = periods["last_30_days"]
    parts = [table(["", "CO₂eq", "Range", "Energy", "Water"], [
        [PERIOD_NAMES[k], mid(u, "gwp"), span(u, "gwp"), mid(u, "energy"), mid(u, "water")]
        for k, u in periods.items()])]
    if month["replies"]:
        parts.append(table(["Models, 30 days", "CO₂eq"],
                           [[model_name(u["model"]), mid(u, "gwp")] for u in month["models"][:TOP]]))
        parts.append(table(["Projects, 30 days", "CO₂eq"],
                           [[Path(u["project"]).name, mid(u, "gwp")] for u in month["projects"][:TOP]]))
    tooltip = "\n\n".join(f"<tt>{escape(p)}</tt>" for p in parts)
    tooltip += "\n\n<small>" + escape("\n".join(notes(snapshot))) + "</small>"
    shown = periods[period]
    return _module("~" + mid(shown, "gwp"), tooltip, "active" if shown["replies"] else "idle")


def render_error(message: str) -> str:
    # Waybar hides a module that prints nothing, so show the failure in the bar.
    return _module("error", escape(f"claude-footprint: {message}"), "error")


def _module(text: str, tooltip: str, css_class: str) -> str:
    return json.dumps({"text": text, "tooltip": tooltip, "class": css_class}, ensure_ascii=False)
