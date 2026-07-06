from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

from aurion_core.canonical_json import canonical_dumps, canonical_hash


def _read_json(path: Path, default: Dict[str, Any]) -> Dict[str, Any]:
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return dict(default)
    return obj if isinstance(obj, dict) else dict(default)


def _write_json(path: Path, doc: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")


def _score_alliances(workdir: Path) -> List[Dict[str, Any]]:
    alliances = _read_json(workdir / "alliances.json", {"schema": "alliances_v0", "alliances": {}, "member_of": {}})
    villages = _read_json(workdir / "villages.json", {"schema": "villages_v0", "villages": {}})

    # villages per player
    v_by_owner: Dict[str, int] = {}
    vdoc = villages.get("villages") if isinstance(villages.get("villages"), dict) else {}
    for _vid, vv in sorted(vdoc.items(), key=lambda it: str(it[0])):
        if not isinstance(vv, dict):
            continue
        owner = str(vv.get("owner_id") or "").strip()
        if owner:
            v_by_owner[owner] = int(v_by_owner.get(owner, 0) or 0) + 1

    a_doc = alliances.get("alliances") if isinstance(alliances.get("alliances"), dict) else {}
    out: List[Dict[str, Any]] = []
    for tag, a in sorted(a_doc.items(), key=lambda it: str(it[0])):
        if not isinstance(a, dict):
            continue
        mem = a.get("members") if isinstance(a.get("members"), list) else []
        mem2 = [str(x) for x in mem if str(x)]
        villages_cnt = sum(int(v_by_owner.get(pid, 0) or 0) for pid in mem2)
        treasury = a.get("treasury") if isinstance(a.get("treasury"), dict) else {}
        score = villages_cnt * 10 + len(mem2) * 2
        out.append({"tag": str(tag), "members": len(mem2), "villages": villages_cnt, "treasury": treasury, "score": int(score)})
    out.sort(key=lambda r: (-int(r.get("score", 0) or 0), str(r.get("tag") or "")))
    return out


def _build_carry_over_snapshot(*, wd: Path, season_id: int) -> Dict[str, Any]:
    from game.mvp.world_config import load_world_config

    cfg = load_world_config(str(wd))
    season_cfg = cfg.get("season") if isinstance(cfg.get("season"), dict) else {}
    carry_cfg = season_cfg.get("carry_over") if isinstance(season_cfg.get("carry_over"), dict) else {}

    players_doc = _read_json(wd / "players.json", {"schema": "players_v0", "players": {}})
    pmap = players_doc.get("players") if isinstance(players_doc.get("players"), dict) else {}

    snapshot_players: Dict[str, Any] = {}
    for pid, pv in sorted(pmap.items(), key=lambda it: str(it[0])):
        if not isinstance(pv, dict):
            continue
        meta: Dict[str, Any] = {}
        for k in ["badges", "reputation", "cosmetics"]:
            if carry_cfg.get(k) is True:
                meta[k] = pv.get(k)
        if meta:
            snapshot_players[str(pid)] = meta

    return {"schema": "carry_over_v1", "season_id": int(season_id), "players": snapshot_players}


def run_season_end(*, workdir: str, reason: str) -> Dict[str, Any]:
    wd = Path(workdir)
    wd.mkdir(parents=True, exist_ok=True)
    ops = wd / "ops"
    ops.mkdir(parents=True, exist_ok=True)

    # 1) Season export + rewards (deterministic)
    from game.mvp.season_v1 import write_season_end_export, apply_season_rewards

    export = write_season_end_export(str(wd))
    rewards = apply_season_rewards(str(wd))

    # 2) Scoreboard
    scoreboard = _score_alliances(wd)

    # 3) Freeze world + mark season end (do NOT bump season_id here; reset ritual advances it)
    world_path = wd / "world.json"
    world = _read_json(world_path, {"schema": "world_v0", "tick": 0, "params": {}})
    params = world.get("params") if isinstance(world.get("params"), dict) else {}
    season_id = int(params.get("season_id") or 0)
    params["season_end_reason"] = str(reason)
    params["season_end_tick"] = int(world.get("tick") or 0)
    world["params"] = params
    world["frozen"] = True
    _write_json(world_path, world)

    # 3.5) Carry-over SSOT snapshot + proof
    carry = _build_carry_over_snapshot(wd=wd, season_id=int(season_id))
    carry_hash = canonical_hash(carry)
    _write_json(ops / "carry_over_snapshot.json", carry)
    _write_json(ops / "carry_over_proof.json", {"schema": "carry_over_proof_v1", "season_id": int(season_id), "carry_hash": carry_hash})

    # 3.6) DAO pending enactments SSOT snapshot for next season (season_id+1)
    from game.mvp.dao_enactments import build_pending_enactments_for_next_season

    dao_pending = build_pending_enactments_for_next_season(workdir=str(wd), next_season_id=int(season_id) + 1)

    # 4) Hall of fame append (bounded)
    hof_path = ops / "hall_of_fame.json"
    hof = _read_json(hof_path, {"schema": "hall_of_fame_v0", "entries": []})
    entries = hof.get("entries") if isinstance(hof.get("entries"), list) else []
    entry = {
        "season_id": int(season_id),
        "reason": str(reason),
        "winner": str(scoreboard[0]["tag"]) if scoreboard else "",
        "scoreboard": scoreboard,
        "export_ref": export.get("export_path") if isinstance(export, dict) else "",
    }
    entries.append(entry)
    while len(entries) > 50:
        entries.pop(0)
    hof["entries"] = entries
    _write_json(hof_path, hof)

    report = {
        "ok": True,
        "season_id": int(season_id),
        "winner": entry["winner"],
        "scoreboard": scoreboard,
        "export": export,
        "rewards": rewards,
        "carry_over": {"carry_hash": carry_hash, "snapshot_path": "ops/carry_over_snapshot.json"},
        "dao_pending": dao_pending,
    }
    _write_json(ops / "season_end_report.json", report)
    return report


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--reason", default="manual")
    ns = ap.parse_args(argv)
    rep = run_season_end(workdir=str(ns.workdir), reason=str(ns.reason))
    return 0 if rep.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
