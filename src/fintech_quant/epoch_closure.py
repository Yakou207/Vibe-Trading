"""Closure marker for a paper-validation epoch.

``epoch_closure.json`` sits beside the paper pipeline state and names the anchor it closes. The
epoch is closed only while the state still points at that anchor, so a new epoch reopens the
paper cycle without touching the old record.
"""

from __future__ import annotations

import json
from pathlib import Path

CLOSURE_NAME = "epoch_closure.json"


def epoch_closed(state_path: Path) -> bool:
    closure_path = state_path.with_name(CLOSURE_NAME)
    if not closure_path.exists():
        return False
    closure = json.loads(closure_path.read_text(encoding="utf-8"))
    state = json.loads(state_path.read_text(encoding="utf-8"))
    return closure["validation_anchor"]["sha256"] == state["validation_anchor"]["sha256"]
