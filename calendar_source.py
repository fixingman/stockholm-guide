#!/usr/bin/env python3
"""Calendar-only publication is independent of newsletter email authorization."""
import json
from datetime import datetime
from pathlib import Path

def selected_source(root=Path(".")):
    root = Path(root)
    current = root / "issues/current.json"
    override = root / "issues/calendar-current.json"
    if not override.exists():
        return current
    read = lambda p: json.loads(p.read_text(encoding="utf-8"))
    public, approved = read(current), read(override)
    # A future regular production edition supersedes the older calendar snapshot.
    # An equal-window production release takes precedence as well.
    if approved.get("draft_status") != "editorially_complete":
        raise ValueError("Explicit calendar snapshot must be editorially complete")
    def key(issue):
        return datetime.fromisoformat(issue["window_start"]).date()
    return override if key(approved) > key(public) else current

if __name__ == "__main__":
    print(selected_source())
