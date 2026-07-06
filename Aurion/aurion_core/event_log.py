from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

from aurion_core.canonical_json import canonical_dumps


@dataclass(frozen=True)
class EventRecord:
    epoch_id: int
    event_type: str
    actor: str
    payload: Dict[str, Any]
    truth_hash: Optional[str] = None

    def to_json(self) -> Dict[str, Any]:
        d: Dict[str, Any] = {
            "epoch_id": int(self.epoch_id),
            "type": self.event_type,
            "actor": self.actor,
            "payload": self.payload,
        }
        if self.truth_hash is not None:
            d["truth_hash"] = self.truth_hash
        return d


def append_event(workdir: str, record: EventRecord, relpath: str = "events.jsonl") -> None:
    """Append-only event log in TRUTH scope (replayable).

    We store as JSONL with canonical JSON so the same inputs produce the same bytes.
    """
    p = Path(workdir) / relpath
    p.parent.mkdir(parents=True, exist_ok=True)
    line = canonical_dumps(record.to_json())
    with p.open("a", encoding="utf-8") as f:
        f.write(line)
        f.write("\n")
