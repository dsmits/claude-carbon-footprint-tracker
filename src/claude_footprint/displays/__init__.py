"""Displays turn a snapshot (see data.py) into text. They never touch the ledger.

To add one: write a module with `render(snapshot: dict, options: dict) -> str`, and optionally
`render_error(message: str) -> str`, then list it here. It becomes a subcommand.

`options` is the display's own table in the config file, e.g. [displays.waybar].
snapshot["query"] is only there when the user asked for a grouping with --by.
"""

from . import as_json, report, waybar

DISPLAYS = {"report": report, "waybar": waybar, "json": as_json}
