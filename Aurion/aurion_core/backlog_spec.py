from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from aurion_core.canonical_json import canonical_dumps


@dataclass(frozen=True)
class BacklogItem:
    id: str
    severity: str
    scope: str
    trigger: str
    acceptance_tests: List[str]
    auto_plan: List[Dict[str, Any]]
    dependencies: List[str]
    risk: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": "backlog_item_v1",
            "id": self.id,
            "severity": self.severity,
            "scope": self.scope,
            "trigger": self.trigger,
            "acceptance_tests": self.acceptance_tests,
            "auto_plan": self.auto_plan,
            "dependencies": self.dependencies,
            "risk": self.risk,
        }


def write_backlog_item(path: Path, item: BacklogItem) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(canonical_dumps(item.to_dict()) + "\n", encoding="utf-8")
