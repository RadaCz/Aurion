"""Alliance + season strip v1 — read-only join CTA and rank delta for play.html."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


_SCHEMA = "alliance_season_surface_v1"


def _read_json(p: Path, default: Any) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
        return default


def _rank_in_top10(top10: List[Any], player_id: str) -> Optional[int]:
    for i, pid in enumerate(top10):
        if str(pid) == str(player_id):
            return i + 1
    return None


def _rank_delta_from_snapshots(workdir: str, player_id: str) -> Tuple[Optional[int], str]:
    """Compare player position in first vs latest top10 snapshot (ops-only)."""
    p = Path(workdir) / "ops" / "leaderboard_snapshots.jsonl"
    if not p.exists():
        return None, ""
    try:
        lines = [ln for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]
    except (OSError, UnicodeDecodeError, ValueError):
        return None, ""
    if len(lines) < 2:
        return None, ""
    try:
        first = json.loads(lines[0])
        last = json.loads(lines[-1])
    except (json.JSONDecodeError, ValueError, TypeError):
        return None, ""
    t0 = first.get("top10") if isinstance(first.get("top10"), list) else []
    t1 = last.get("top10") if isinstance(last.get("top10"), list) else []
    r0 = _rank_in_top10(t0, player_id)
    r1 = _rank_in_top10(t1, player_id)
    if r0 is not None and r1 is not None and r0 != r1:
        delta = int(r0) - int(r1)
        if delta > 0:
            return delta, f"Moved up +{delta} in top10 today"
        return delta, f"Dropped {abs(delta)} in top10 today"
    return None, ""


def _joinable_alliance(workdir: str) -> Optional[Dict[str, Any]]:
    doc = _read_json(Path(workdir) / "alliances.json", {"alliances": {}, "member_of": {}})
    alliances = doc.get("alliances") if isinstance(doc.get("alliances"), dict) else {}
    for tag in sorted(alliances.keys(), key=lambda x: str(x)):
        a = alliances.get(tag)
        if not isinstance(a, dict):
            continue
        mem = a.get("members") if isinstance(a.get("members"), list) else []
        n = len([m for m in mem if str(m)])
        max_m = int(a.get("max_members") or 50)
        if n < max_m:
            return {
                "tag": str(tag),
                "name": str(a.get("name") or tag),
                "members_count": n,
                "max_members": max_m,
            }
    return None


def build_alliance_season_surface(
    workdir: str,
    *,
    player_id: str,
    in_alliance: bool = False,
    rank: int = 0,
    raids_won: int = 0,
    season_id: Optional[str] = None,
    ticks_left: Optional[int] = None,
) -> Dict[str, Any]:
    """Minimal alliance join CTA + season rank movement (read-only)."""
    pid = str(player_id or "").strip()
    rank_delta, delta_label = _rank_delta_from_snapshots(workdir, pid)

    alliance_join = None
    if not in_alliance and int(raids_won or 0) >= 2:
        cand = _joinable_alliance(workdir)
        if cand:
            alliance_join = {
                "tag": cand["tag"],
                "label": f"Join [{cand['tag']}]",
                "label_key": "alliance.joinCta",
                "label_params": {"tag": cand["tag"]},
                "detail": f"{cand['name']} · {cand['members_count']}/{cand['max_members']} members",
                "detail_key": "alliance.joinCtaDetail",
                "detail_params": {"name": cand["name"], "n": cand["members_count"], "max": cand["max_members"]},
                "api": "/api/game/alliances/join",
            }
        else:
            alliance_join = {
                "tag": None,
                "label": "Found the first alliance",
                "label_key": "alliance.createFirstCta",
                "label_params": {},
                "detail": "No alliance with an open slot on the map yet — be first.",
                "detail_key": "alliance.createFirstDetail",
                "detail_params": {},
                "api": "/api/game/alliances/create",
            }

    season_headline = ""
    if season_id:
        left = int(ticks_left or 0)
        season_headline = f"Season {season_id}"
        if left > 0:
            season_headline += f" · {left} ticks left"
    if rank > 0:
        season_headline = (season_headline + " · " if season_headline else "") + f"Rank #{rank}"
    if rank_delta and rank_delta > 0:
        season_headline = (season_headline + " · " if season_headline else "") + f"↑ +{rank_delta} today"
    elif delta_label:
        season_headline = (season_headline + " · " if season_headline else "") + delta_label

    return {
        "schema": _SCHEMA,
        "season_id": season_id,
        "ticks_left": ticks_left,
        "rank": int(rank or 0),
        "rank_delta_today": rank_delta,
        "headline": season_headline or None,
        "alliance_join": alliance_join,
    }
