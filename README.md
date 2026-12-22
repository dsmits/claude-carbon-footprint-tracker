# Claude Code carbon footprint

Keeps a running estimate of the CO₂, energy and water behind your Claude Code
usage, and shows it in Waybar or the terminal. Everything is computed locally with
[EcoLogits](https://ecologits.ai); no usage data leaves the machine.

![The widget in Waybar, with its tooltip open](claude-carbon-footprint.png)

*Example in Waybar: today's estimate in the bar, details on hover.*

    uv tool install .
    claude-footprint          # terminal report
    claude-footprint waybar   # JSON for a Waybar custom module
    claude-footprint json     # all the data, for any other display

## Aggregations

Group by any combination of `hour` (of the day), `day`, `week`, `month`, `year`,
`model`, `project`, `session` and `agent` (main or subagent), and filter:

    claude-footprint --by month
    claude-footprint --by week,model --since 30d
    claude-footprint --by day --project osipy --since 2026-12-01 --until 2026-12-15
    claude-footprint json --by project,model     # same, under "query" in the JSON

## How it fits together

    transcripts → ledger.py → estimate.py → data.py ─ snapshot ─→ displays/*

- `ledger.py` reads new lines from `~/.claude/projects` into
  `~/.local/share/claude-carbon-footprint/ledger.db`, one row per reply.
- `estimate.py` adds EcoLogits estimates to the rows.
- `data.py` aggregates the ledger into one plain dict, the snapshot.
- `displays/` turns a snapshot into text, and knows nothing about the rest.

Every command first picks up new usage. Claude Code deletes transcripts after 30
days by default, so run one at least that often (the Waybar module does). **The
ledger is the only record of older usage: back it up if you care about it.**

## Building another display

Outside this package, in any language: run `claude-footprint json`. Inside it: add
a module with `render(snapshot, options) -> str` to `displays/` and list it in
`displays/__init__.py`; it becomes a subcommand.

The snapshot has `periods` (`today`, `last_7_days`, `last_30_days`, `all_time`, each
with totals plus `models` and `projects`) and `days`. Each entry has token counts and
`gwp`, `energy`, `water`, `pe` and `adpe` as `{min, mid, max}`, in the units listed
under `units`. For example:

    claude-footprint json | jq '.periods.today.gwp.mid * 1000'   # grams today

## Waybar module

    "custom/claude_footprint": {
        "exec": "$HOME/.local/bin/claude-footprint waybar",
        "return-type": "json",
        "interval": 60,
        "format": "󰌪 {}",
        "on-click": "kitty --hold $HOME/.local/bin/claude-footprint",
    }

## Settings

Optional, in `~/.config/claude-carbon-footprint/config.toml`. A change applies to
the whole history.

    zone = "WOR"     # electricity mix: WOR is the world average, or USA, FRA, ...

    [models]         # stand-ins for models EcoLogits does not know
    claude-opus-5-6 = "claude-opus-5-5"

    [displays.waybar]
    period = "today" # total shown in the bar: today, last_7_days, last_30_days, all_time

Without an entry, an unknown model uses the closest earlier version in its family.

## How far to trust the numbers

- They are estimates. Anthropic does not publish model sizes, so EcoLogits guesses
  them. Single figures are the midpoint of a wide range.
- EcoLogits only models output tokens. Claude Code reads a lot of input and cache,
  so the real footprint is probably higher. The ledger stores all token counts, so a
  better method can be applied to old usage later.
- Only Claude Code on this machine is counted, not claude.ai or other devices.
