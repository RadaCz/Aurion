"""OPS-only metrics history helpers.

This module is intentionally NOT used by game truth.
It only appends small summaries of test runs to JSONL for human inspection.

Determinism note:
- We avoid wall-clock timestamps.
- Run IDs are derived from deterministic inputs.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict


def append_jsonl(path: Path, obj: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(obj, ensure_ascii=False, sort_keys=True)
    with path.open("a", encoding="utf-8", newline="\n") as f:
        f.write(line)
        f.write("\n")


def stable_run_id(*parts: Any) -> str:
    s = "|".join(str(p) for p in parts)
    # cheap stable id (no hashlib dependency needed here)
    acc = 0
    for ch in s:
        acc = (acc * 131 + ord(ch)) % 1000000007
    return f"r{acc:09d}"
