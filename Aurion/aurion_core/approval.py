from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional


@dataclass(frozen=True)
class Approval:
    """Approval record (ops-side), referenced by patch_id.

    Stored in ops/approvals/<patch_id>.json
    """
    patch_id: str
    approved_by: str
    reason: str
    approved_at: str  # ISO string (ops-only; not in truth)
    extra: Optional[Dict[str, Any]] = None

    def to_json(self) -> Dict[str, Any]:
        d: Dict[str, Any] = {
            "patch_id": self.patch_id,
            "approved_by": self.approved_by,
            "reason": self.reason,
            "approved_at": self.approved_at,
        }
        if self.extra:
            d["extra"] = self.extra
        return d


def approval_exists(workdir: str, patch_id: str) -> bool:
    p = Path(workdir) / "ops" / "approvals" / f"{patch_id}.json"
    return p.exists()


def load_approval(workdir: str, patch_id: str) -> Optional[Dict[str, Any]]:
    p = Path(workdir) / "ops" / "approvals" / f"{patch_id}.json"
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))



def approval_exists_for_patch(workdir, patch_id: str) -> bool:
    from pathlib import Path
    p = Path(workdir) / 'ops' / 'approvals' / f'{patch_id}.json'
    return p.exists()
