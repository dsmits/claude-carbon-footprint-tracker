"""Terminal report."""

from .text import PERIOD_NAMES, mid, model_name, notes, project_path, span, table

DAYS = 14
HEAD = ["Replies", "Output tokens", "CO₂eq", "CO₂eq range", "Energy", "Water"]


def _row(name: str, u: dict) -> list[str]:
    return [name, str(u["replies"]), f"{u['output_tokens']:,}",
            mid(u, "gwp"), span(u, "gwp"), mid(u, "energy"), mid(u, "water")]


def _query(query: dict) -> str:
    names = {"model": model_name, "project": project_path}
    by = query["by"]
    rows = [[names.get(d, str)(u[d]) for d in by] + _row("", u)[1:] for u in query["groups"]]
    total = ["Total", *[""] * (len(by) - 1), *_row("", query["total"])[1:]]
    return table([*(d.capitalize() for d in by), *HEAD], [*rows, total], left=len(by))


def render(snapshot: dict, options: dict) -> str:
    if "query" in snapshot:
        return _query(snapshot["query"]) + "\n\n" + "\n".join(notes(snapshot))
    total = snapshot["periods"]["all_time"]
    return "\n\n".join([
        table(["Period", *HEAD], [_row(PERIOD_NAMES[k], u) for k, u in snapshot["periods"].items()]),
        table(["Model, all time", *HEAD], [_row(model_name(u["model"]), u) for u in total["models"]]),
        table(["Project, all time", *HEAD], [_row(project_path(u["project"]), u) for u in total["projects"]]),
        table([f"Last {DAYS} active days", *HEAD], [_row(u["day"], u) for u in snapshot["days"][-DAYS:]]),
        f"All time, also: primary energy {span(total, 'pe')}, "
        f"resource depletion (ADPe) {span(total, 'adpe')} Sb-eq",
        "\n".join(notes(snapshot)),
    ])
