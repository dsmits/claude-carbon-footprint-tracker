"""Estimate the carbon footprint of your Claude Code usage."""

import argparse
import sys

from . import data
from .displays import DISPLAYS


def main() -> int:
    parser = argparse.ArgumentParser(prog="claude-footprint", description=__doc__)
    parser.add_argument("display", nargs="?", choices=DISPLAYS, default="report")
    group = parser.add_argument_group("grouping (for report and json)")
    group.add_argument("--by", metavar="A,B", help=f"group by one or more of: {', '.join(data.DIMENSIONS)}")
    group.add_argument("--since", metavar="DAY", help="first day: 2026-12-01, or 7d for the last 7 days")
    group.add_argument("--until", metavar="DAY", help="last day, same forms")
    group.add_argument("--model", metavar="TEXT", help="only models whose name contains TEXT")
    group.add_argument("--project", metavar="TEXT", help="only projects whose path contains TEXT")
    args = parser.parse_args()
    filters = {k: getattr(args, k) for k in ("since", "until", "model", "project")}
    if any(filters.values()) and not args.by:
        parser.error("--since, --until, --model and --project need --by")
    if args.by and args.display == "waybar":
        parser.error("--by does not apply to waybar; set its period in the config file")
    query = {"by": args.by.split(","), **filters} if args.by else None

    display = DISPLAYS[args.display]
    try:
        config = data.load_config()
        options = config.get("displays", {}).get(args.display, {})
        print(display.render(data.refresh(config, query), options))
    except Exception as e:
        if hasattr(display, "render_error"):
            print(display.render_error(str(e)))
            return 0
        print(f"claude-footprint: {e}", file=sys.stderr)
        return 1
    return 0
