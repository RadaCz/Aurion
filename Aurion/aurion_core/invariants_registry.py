from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

DEFAULT_REGISTRY_PATH = Path(__file__).resolve().parents[1] / "data" / "invariants_v1.json"


@dataclass(frozen=True)
class InvariantSpec:
    id: str
    severity: str  # HARD | SOFT
    scope: str     # game | studio | infra | global
    description: str
    auto_fix_hint: Optional[str] = None


def load_invariants_registry(path: Optional[Path] = None) -> List[InvariantSpec]:
    p = path or DEFAULT_REGISTRY_PATH
    data = json.loads(p.read_text(encoding="utf-8"))
    out: List[InvariantSpec] = []
    for item in data.get("invariants", []):
        out.append(InvariantSpec(
            id=str(item["id"]),
            severity=str(item["severity"]),
            scope=str(item["scope"]),
            description=str(item["description"]),
            auto_fix_hint=item.get("auto_fix_hint"),
        ))
    return out
