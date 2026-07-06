from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Tuple


def _read_json(path: Path) -> Dict[str, Any]:
    try:
        raw = path.read_text(encoding="utf-8")
        obj = json.loads(raw)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        raise AssertionError("PVP_RATING_READ_FAILED") from e
    if not isinstance(obj, dict):
        raise AssertionError("PVP_RATING_DOC_NOT_OBJECT")
    return obj


def _write_json(path: Path, obj: Dict[str, Any]) -> None:
    try:
        raw = json.dumps(obj, ensure_ascii=False, sort_keys=True)
    except (TypeError, ValueError) as e:
        raise AssertionError("PVP_RATING_DUMPS_FAILED") from e
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(raw + "\n", encoding="utf-8")
    tmp.replace(path)


def _expected_win_pct_linear(*, rating_a: int, rating_b: int) -> int:
    """Return expected win chance for A vs B in integer percent (10..90), deterministic.

    Model: linear vs rating difference, capped.
    """
    diff = int(rating_b) - int(rating_a)
    if diff > 400:
        diff = 400
    if diff < -400:
        diff = -400
    # 20 rating points -> 1% shift
    shift = int(diff) // 20
    exp = 50 + int(shift)
    if exp < 10:
        exp = 10
    if exp > 90:
        exp = 90
    return int(exp)


def apply_pvp_rating_update(
    *,
    workdir: str,
    tick: int,
    attacker_id: str,
    defender_id: str,
    winner_side: str,
    battle_event_id: str,
) -> Dict[str, Any]:
    """Deterministically update PvP ratings for a player-vs-player battle.

    Inputs:
      workdir: filesystem workdir
      tick: resolve tick
      attacker_id/defender_id: player ids (non-empty)
      winner_side: "attacker" | "defender" | "" (no update)
      battle_event_id: event id used for snapshot/tx id stability

    Returns:
      {"ok":bool, "delta": {"attacker":int,"defender":int}, "ratings_after": {...}}
    """
    a = str(attacker_id or "").strip()
    d = str(defender_id or "").strip()
    ws = str(winner_side or "").strip()
    if not a or not d or a == d:
        return {"ok": True, "applied": False, "reason": "not_pvp"}
    if ws not in ("attacker", "defender"):
        return {"ok": True, "applied": False, "reason": "no_winner"}

    wd = Path(str(workdir))
    ppath = wd / "players.json"
    players_doc = _read_json(ppath) if ppath.exists() else {"schema": "players_v0", "players": {}}
    pmap = players_doc.get("players")
    if not isinstance(pmap, dict):
        pmap = {}
        players_doc["players"] = pmap

    pa = pmap.get(a)
    if not isinstance(pa, dict):
        pa = {}
        pmap[a] = pa
    pd = pmap.get(d)
    if not isinstance(pd, dict):
        pd = {}
        pmap[d] = pd

    ra = int(pa.get("pvp_rating") or 1000)
    rd = int(pd.get("pvp_rating") or 1000)

    exp_a = _expected_win_pct_linear(rating_a=ra, rating_b=rd)
    exp_d = 100 - int(exp_a)
    k = 16
    a_actual = 100 if ws == "attacker" else 0
    d_actual = 100 - int(a_actual)
    da = (int(k) * (int(a_actual) - int(exp_a))) // 100
    dd = (int(k) * (int(d_actual) - int(exp_d))) // 100
    # Keep conservation: dd should be -da, but integer division can drift by 1.
    if int(da) + int(dd) != 0:
        dd = -int(da)

    ra2 = max(0, int(ra) + int(da))
    rd2 = max(0, int(rd) + int(dd))
    pa["pvp_rating"] = int(ra2)
    pd["pvp_rating"] = int(rd2)
    pa["pvp_last_delta"] = int(da)
    pd["pvp_last_delta"] = int(dd)
    pmap[a] = pa
    pmap[d] = pd
    players_doc["players"] = pmap
    _write_json(ppath, players_doc)

    # Snapshot ladder weekly (every 100 ticks). Deterministic: stable sort by rating desc then id.
    if int(tick) % 100 == 0:
        week = int(tick) // 100
        ladder = []
        for pid in sorted([str(x) for x in pmap.keys()]):
            st = pmap.get(pid)
            if not isinstance(st, dict):
                continue
            ladder.append({"player_id": str(pid), "pvp_rating": int(st.get("pvp_rating") or 1000)})
        ladder_sorted = sorted(ladder, key=lambda r: (-int(r.get("pvp_rating") or 0), str(r.get("player_id") or "")))
        doc = {
            "schema": "pvp_ladder_snapshot_v1",
            "tick": int(tick),
            "week_index": int(week),
            "battle_event_id": str(battle_event_id or ""),
            "ladder": ladder_sorted,
        }
        _write_json(wd / "ops" / f"ladder_week_{int(week)}.json", doc)

    return {
        "ok": True,
        "applied": True,
        "delta": {"attacker": int(da), "defender": int(dd)},
        "ratings_after": {"attacker": int(ra2), "defender": int(rd2)},
    }
