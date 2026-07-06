from __future__ import annotations

import json
import os
from copy import deepcopy
from typing import Any, Dict

from .canonical_json import canonical_hash
from .errors import AurionError
from .repo_guard import assert_path_not_in_repo


AUDIT_ONLY_FIELDS = {
    # Allowed in audit logs but must never influence proof/replay hashes.
    "ts",
    "runtime_ms",
    "host",
    "pid",
}


def _strip_audit_only(obj: Any) -> Any:
    """Recursively remove audit-only fields from dicts/lists."""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k in AUDIT_ONLY_FIELDS:
                continue
            out[k] = _strip_audit_only(v)
        return out
    if isinstance(obj, list):
        return [_strip_audit_only(x) for x in obj]
    return obj


def proof_hash_event(event: Dict[str, Any]) -> str:
    """Canonical proof hash of an audit event, ignoring audit-only fields."""
    return canonical_hash(_strip_audit_only(event))


class AuditLog:
    def __init__(self, workdir: str):
        self.path = os.path.join(workdir, "audit.json")
        # Runtime guard: never allow repo writes.
        assert_path_not_in_repo(os.path.abspath(self.path))
        self.events = []
        self.logical_tick = 0
        self.frozen = False

    def record(self, kind: str, data: Any = None, **audit_fields: Any) -> None:
        if self.frozen:
            raise AurionError("Audit is frozen; refusing to record")
        # Audit fields (ts/runtime_ms/host/pid) are allowed but excluded from proof hashes.
        self.logical_tick += 1
        entry: Dict[str, Any] = {"t": kind, "d": data, "tick": self.logical_tick}
        entry.update(audit_fields)

        if self.events:
            entry["prev_hash"] = proof_hash_event(self.events[-1])

        self.events.append(entry)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.events, f, indent=2, ensure_ascii=False, sort_keys=True)

    def freeze(self) -> None:
        self.frozen = True

    def actions(self) -> list:
        return [e.get("d") for e in self.events if e.get("t") == "ACTION"]

    def current_tick(self) -> int:
        return int(self.logical_tick)

    @staticmethod
    def replay(path: str) -> bool:
        with open(path, encoding="utf-8") as f:
            events = json.load(f)
        if not events:
            raise AurionError("Audit is empty")
        if events[-1].get("t") != "VERDICT":
            raise AurionError("Audit missing verdict")
        for i, ev in enumerate(events):
            tick = ev.get("tick")
            if not isinstance(tick, int) or tick != i + 1:
                raise AurionError("Audit tick sequence broken")
        for i in range(1, len(events)):
            if events[i].get("prev_hash") != proof_hash_event(events[i - 1]):
                raise AurionError("Audit hash-chain broken")
        return True
