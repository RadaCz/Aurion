from __future__ import annotations

"""Region control (WORLD v1).

Goal: make the map a political object (Travian-like): alliances compete for regions.

This module is OFFLINE / ops-oriented: it reads TRUTH files and writes a deterministic
report used by season_end_export.

Determinism requirements:
- No wall-clock, no randomness.
- Always iterate with sorted() order.
"""

from pathlib import Path
from typing import Any, Dict, Tuple


def _read_json(path: Path, default: Dict[str, Any]) -> Dict[str, Any]:
    if not path.exists():
        return dict(default)
    txt = path.read_text(encoding="utf-8")
    import json

    obj = json.loads(txt)
    return obj if isinstance(obj, dict) else dict(default)


def _region_id(x: int, y: int, *, region_size: int) -> str:
    rs = max(1, int(region_size))
    return f"{int(x) // rs}:{int(y) // rs}"


def compute_region_control(workdir: str, *, region_size: int = 10) -> Dict[str, Any]:
    """Compute region ownership based on village presence.

    Ownership rule (WORLD v1): the alliance with most villages in the region controls it.
    Tie-breaker: lexicographically smallest alliance tag.

    Players without alliance are treated as tag "_solo".
    """

    wd = Path(workdir)
    villages = _read_json(wd / "villages.json", {"schema": "villages_v0", "villages": {}})
    alliances = _read_json(wd / "alliances.json", {"schema": "alliances_v0", "alliances": {}, "member_of": {}})

    member_of = alliances.get("member_of") if isinstance(alliances.get("member_of"), dict) else {}

    # region -> tag -> count
    counts: Dict[str, Dict[str, int]] = {}

    vs = villages.get("villages") if isinstance(villages.get("villages"), dict) else {}
    for vid, v in sorted(vs.items()):
        if not isinstance(v, dict):
            continue
        try:
            x = int(v.get("x", 0) or 0)
            y = int(v.get("y", 0) or 0)
        except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
            x, y = 0, 0
        owner = v.get("owner_id")
        if not isinstance(owner, str) or not owner:
            continue
        tag = member_of.get(owner)
        if not isinstance(tag, str) or not tag:
            tag = "_solo"
        rid = _region_id(x, y, region_size=region_size)
        rc = counts.get(rid)
        if rc is None:
            rc = {}
            counts[rid] = rc
        rc[tag] = int(rc.get(tag, 0)) + 1

    # winners per region
    region_winners: Dict[str, Dict[str, Any]] = {}
    dominance: Dict[str, int] = {}

    for rid, rc in sorted(counts.items()):
        # select max count; stable tiebreak by sorted tag
        best_tag = "_solo"
        best_n = -1
        for tag, n in sorted(rc.items()):
            if int(n) > best_n:
                best_n = int(n)
                best_tag = str(tag)
        region_winners[rid] = {"tag": best_tag, "villages": int(best_n), "breakdown": {k: int(v) for k, v in sorted(rc.items())}}
        dominance[best_tag] = int(dominance.get(best_tag, 0)) + 1

    # overall winner
    overall_tag = "_solo"
    overall_n = -1
    for tag, n in sorted(dominance.items()):
        if int(n) > overall_n:
            overall_n = int(n)
            overall_tag = str(tag)

    return {
        "schema": "region_control_v1",
        "schema_version": 1,
        "region_size": int(max(1, region_size)),
        "regions": region_winners,
        "dominance": {k: int(v) for k, v in sorted(dominance.items())},
        "overall_winner": {"tag": overall_tag, "regions": int(overall_n if overall_n >= 0 else 0)},
    }


def write_region_control_report(workdir: str, *, region_size: int = 10) -> Dict[str, Any]:
    wd = Path(workdir)
    rep = compute_region_control(str(wd), region_size=region_size)
    out_dir = wd / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "region_control_v1.json"
    import json

    out_path.write_text(json.dumps(rep, ensure_ascii=False, sort_keys=True, separators=(",", ":")), encoding="utf-8")
    return {"ok": True, "path": str(out_path), "report": rep}
