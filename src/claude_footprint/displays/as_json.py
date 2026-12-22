"""The raw snapshot, for displays written outside this package."""

import json


def render(snapshot: dict, options: dict) -> str:
    return json.dumps(snapshot, ensure_ascii=False, indent=2)
