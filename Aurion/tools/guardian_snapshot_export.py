"""tools.guardian_snapshot_export

Guardian snapshot (V1).

This is an OFFLINE artifact for ops visibility.

Inputs
------
Reads existing work_root truth/state files (best-effort):
  - truth/world.json
  - truth/players.json
  - truth/villages.json

Outputs
-------
Writes:
  - reports/guardian_snapshot.json

Determinism
-----------
No time/random/network.
All iterated dicts/lists are sorted before hashing/serializing.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

from aurion_core.canonical_json import canonical_dumps


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
        return None


def _sha256_bytes(data: bytes) -> str:
    h = hashlib.sha256()
    h.update(data)
    return h.hexdigest()


def _stable_kv_list(obj: Any) -> List[Tuple[str, str]]:
    if not isinstance(obj, dict):
        return []
    out: List[Tuple[str, str]] = []
    for k, v in obj.items():
        out.append((str(k), str(v)))
    out.sort(key=lambda kv: kv[0])
    return out


def export_guardian_snapshot(*, work_root: Path) -> None:
    out_path = work_root / "reports" / "guardian_snapshot.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    world = _read_json(work_root / "truth" / "world.json")
    players = _read_json(work_root / "truth" / "players.json")
    villages = _read_json(work_root / "truth" / "villages.json")

    if not isinstance(world, dict):
        payload: Dict[str, Any] = {"schema": "guardian_snapshot_v1", "ok": False, "reason": "missing_world"}
        out_path.write_text(canonical_dumps(payload), encoding="utf-8")
        return

    tick = int(world.get("tick") or 0)
    seed = int(world.get("seed") or 0)

    # Minimal invariant surface that is cheap and stable.
    gov = world.get("governance") if isinstance(world.get("governance"), dict) else {}
    gov_active = gov.get("active_proposals") if isinstance(gov, dict) else []
    gov_acc = gov.get("accepted_proposals") if isinstance(gov, dict) else []

    player_count = 0
    if isinstance(players, dict):
        pmap = players.get("players")
        if isinstance(pmap, dict):
            player_count = len(pmap)

    village_count = 0
    if isinstance(villages, dict):
        vmap = villages.get("villages")
        if isinstance(vmap, dict):
            village_count = len(vmap)

    # World.stats is optional but provides invariant hooks.
    stats = world.get("stats") if isinstance(world.get("stats"), dict) else {}
    stats_kv = _stable_kv_list(stats)
    stats_hash = _sha256_bytes(canonical_dumps(stats_kv).encode("utf-8"))

    payload2: Dict[str, Any] = {
        "schema": "guardian_snapshot_v1",
        "ok": True,
        "tick": tick,
        "seed": seed,
        "counts": {
            "players": int(player_count),
            "villages": int(village_count),
            "governance_active": int(len(gov_active)) if isinstance(gov_active, list) else 0,
            "governance_accepted": int(len(gov_acc)) if isinstance(gov_acc, list) else 0,
        },
        "stats": {
            "keys": [k for (k, _v) in stats_kv],
            "hash": str(stats_hash),
        },
    }

    out_path.write_text(canonical_dumps(payload2), encoding="utf-8")


def main() -> int:
    import argparse

    p = argparse.ArgumentParser(description="Export guardian snapshot")
    p.add_argument("--work-root", required=True)
    args = p.parse_args()
    export_guardian_snapshot(work_root=Path(str(args.work_root)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
