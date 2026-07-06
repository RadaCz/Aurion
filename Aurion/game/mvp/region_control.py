from __future__ import annotations

from typing import Any, Dict, Set, Tuple


def region_id_for(x: int, y: int, *, size: int = 10) -> str:
    s = max(1, int(size))
    rx = int(x) // s
    ry = int(y) // s
    return f"R_{rx}_{ry}"


def compute_region_scores(villages: Dict[str, Any], *, size: int = 10) -> Dict[str, int]:
    vmap = villages.get("villages") if isinstance(villages, dict) else {}
    scores: Dict[str, int] = {}
    if not isinstance(vmap, dict):
        return scores
    for v in vmap.values():
        if not isinstance(v, dict):
            continue
        x = int(v.get("x") or 0)
        y = int(v.get("y") or 0)
        rid = region_id_for(x, y, size=size)
        res = v.get("resources") if isinstance(v.get("resources"), dict) else {}
        troops = v.get("troops") if isinstance(v.get("troops"), dict) else {}
        score = sum(int(res.get(k, 0) or 0) for k in ("wood", "clay", "iron", "food")) + 10 * sum(int(t) for t in troops.values() if isinstance(t, (int, str)))
        scores[rid] = int(scores.get(rid, 0)) + int(score)
    return scores


def player_regions(villages: Dict[str, Any], *, size: int = 10) -> Dict[str, Set[str]]:
    vmap = villages.get("villages") if isinstance(villages, dict) else {}
    out: Dict[str, Set[str]] = {}
    if not isinstance(vmap, dict):
        return out
    for v in vmap.values():
        if not isinstance(v, dict):
            continue
        pid = str(v.get("owner_id") or "")
        rid = region_id_for(int(v.get("x") or 0), int(v.get("y") or 0), size=size)
        out.setdefault(pid, set()).add(rid)
    return out


def region_buffs(scores: Dict[str, int], *, threshold: int = 500) -> Dict[str, Dict[str, float]]:
    buffs: Dict[str, Dict[str, float]] = {}
    for rid, score in scores.items():
        if int(score) >= int(threshold):
            buffs[rid] = {"prod_mult": 1.1, "build_speed_mult": 1.05}
    return buffs


def overextension_penalty(regions: Set[str], *, max_regions: int = 3) -> float:
    if len(regions) <= int(max_regions):
        return 1.0
    extra = len(regions) - int(max_regions)
    return max(0.5, 1.0 - 0.05 * int(extra))


def village_region_effects(villages: Dict[str, Any], *, size: int = 10, threshold: int = 500, max_regions: int = 3) -> Dict[str, Dict[str, float]]:
    scores = compute_region_scores(villages, size=size)
    buffs = region_buffs(scores, threshold=threshold)
    preg = player_regions(villages, size=size)
    out: Dict[str, Dict[str, float]] = {}
    vmap = villages.get("villages") if isinstance(villages, dict) else {}
    if not isinstance(vmap, dict):
        return out
    for vid, v in vmap.items():
        if not isinstance(v, dict):
            continue
        rid = region_id_for(int(v.get("x") or 0), int(v.get("y") or 0), size=size)
        pid = str(v.get("owner_id") or "")
        base = buffs.get(rid, {"prod_mult": 1.0, "build_speed_mult": 1.0})
        penalty = overextension_penalty(preg.get(pid, set()), max_regions=max_regions)
        out[str(vid)] = {"prod_mult": float(base.get("prod_mult", 1.0)) * float(penalty), "build_speed_mult": float(base.get("build_speed_mult", 1.0))}
    return out
