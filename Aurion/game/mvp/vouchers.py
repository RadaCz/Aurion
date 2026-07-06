from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

from game.mvp.item_registry import resolve_template
from game.mvp.items import spend_items
from game.mvp.world_config import load_world_config


def _read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return default


def _write_json(path: Path, obj: Any) -> None:
    from aurion_core.canonical_json import canonical_dumps

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(canonical_dumps(obj) + "\n", encoding="utf-8", newline="\n")


def redeem_voucher(
    workdir: str,
    *,
    player_id: str,
    voucher_id: str,
    amount: int = 1,
    client_request_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Redeem a time-voucher (anti-P2W primitive).

    Contract
      - Deterministic: integer-only, sorted keys.
      - Fail-closed: missing registry/template, malformed JSON, or missing player raises.
      - Hard caps: registry template caps.per_season and caps.per_day (if present).

    State
      - Consumes the voucher item from items.json (via spend_items).
      - Records usage in players.json -> players[pid].vouchers_used[season_id][voucher_id].
      - Records per-day usage in players.json -> players[pid].vouchers_used_day[day_id][voucher_id].
      - Applies an optional buff to players.json -> players[pid].buffs (until_tick), if registry defines effects.
      - Emits OPS-only audit in ops/vouchers_redeemed.json (bounded).
    """
    if int(amount) <= 0:
        raise AssertionError("VOUCHER_REDEEM_AMOUNT_NONPOSITIVE")

    wd = Path(workdir)
    world = _read_json(wd / "world.json", {})
    if not isinstance(world, dict):
        raise AssertionError("WORLD_JSON_NOT_OBJECT")
    tick = int(world.get("tick") or 0)
    season = world.get("season") if isinstance(world.get("season"), dict) else {}
    season_id = str(season.get("season_id") or "S1")

    cfg = load_world_config(str(wd))
    day_len = 1000
    try:
        metrics = cfg.get("metrics") if isinstance(cfg, dict) else {}
        if isinstance(metrics, dict):
            day_len = int(metrics.get("day_len") or 1000)
    except (ValueError, TypeError):
        day_len = 1000
    if day_len <= 0:
        day_len = 1000
    day_id = str(int(tick) // int(day_len))

    pid = str(player_id)
    vid = str(voucher_id)

    tpl = resolve_template(vid)
    if tpl is None:
        raise AssertionError("VOUCHER_REGISTRY_TEMPLATE_MISSING")
    if str(tpl.type or "") != "voucher":
        raise AssertionError("VOUCHER_TEMPLATE_WRONG_TYPE")
    per_season = int(tpl.caps.get("per_season") or 0)
    per_day = int(tpl.caps.get("per_day") or 0)
    if per_season <= 0:
        raise AssertionError("VOUCHER_CAPS_PER_SEASON_MISSING")

    # Enforce caps and apply effects via players.json.
    players_path = wd / "players.json"
    players_doc = _read_json(players_path, {"schema": "players_v0", "schema_version": 1, "players": {}})
    if not isinstance(players_doc, dict):
        raise AssertionError("PLAYERS_JSON_NOT_OBJECT")
    pmap = players_doc.get("players")
    if not isinstance(pmap, dict):
        raise AssertionError("PLAYERS_JSON_PLAYERS_NOT_OBJECT")
    p = pmap.get(pid)
    if not isinstance(p, dict):
        raise AssertionError("PLAYER_NOT_FOUND")

    vu = p.get("vouchers_used")
    if not isinstance(vu, dict):
        vu = {}
    srec = vu.get(season_id)
    if not isinstance(srec, dict):
        srec = {}
    used_season = int(srec.get(vid) or 0)
    if int(used_season) + int(amount) > int(per_season):
        raise AssertionError("VOUCHER_CAP_EXCEEDED_SEASON")

    vud = p.get("vouchers_used_day")
    if not isinstance(vud, dict):
        vud = {}
    drec = vud.get(day_id)
    if not isinstance(drec, dict):
        drec = {}
    used_day = int(drec.get(vid) or 0)
    if per_day > 0 and int(used_day) + int(amount) > int(per_day):
        raise AssertionError("VOUCHER_CAP_EXCEEDED_DAY")

    # Consume voucher item (fail-closed on insufficient inventory).
    spend_res = spend_items(workdir=str(wd), player_id=pid, items={vid: int(amount)})
    if not bool(spend_res.get("ok")):
        raise AssertionError("VOUCHER_INVENTORY_INSUFFICIENT")

    # Persist usage.
    srec[vid] = int(used_season) + int(amount)
    vu[season_id] = srec
    drec[vid] = int(used_day) + int(amount)
    vud[day_id] = drec
    p["vouchers_used"] = vu
    p["vouchers_used_day"] = vud

    # Optional effects -> player buff record (until_tick).
    eff = tpl.effects if isinstance(tpl.effects, dict) else {}
    kind = str(eff.get("kind") or "")
    dur = int(eff.get("duration_ticks") or 0)
    stats = eff.get("stats") if isinstance(eff.get("stats"), dict) else {}
    if kind and dur > 0 and isinstance(stats, dict):
        buffs = p.get("buffs")
        if not isinstance(buffs, list):
            buffs = []
        buffs.append({
            "buff_key": f"voucher:{vid}",
            "since_tick": int(tick),
            "until_tick": int(tick) + int(dur),
            "kind": kind,
            "stats": {str(k): stats[k] for k in sorted(stats.keys())},
        })
        # bounded
        if len(buffs) > 200:
            buffs = buffs[-200:]
        p["buffs"] = buffs

    pmap[pid] = p
    players_doc["players"] = pmap
    _write_json(players_path, players_doc)

    # OPS-only audit (bounded)
    ops_path = wd / "ops" / "vouchers_redeemed.json"
    ops_path.parent.mkdir(parents=True, exist_ok=True)
    ops_doc = _read_json(ops_path, {"schema": "vouchers_redeemed_v1", "items": []})
    items = ops_doc.get("items") if isinstance(ops_doc, dict) else []
    if not isinstance(items, list):
        items = []
    items.append({
        "player_id": pid,
        "season_id": season_id,
        "day_id": day_id,
        "voucher_id": vid,
        "amount": int(amount),
        "tick": int(tick),
        "client_request_id": client_request_id,
    })
    if len(items) > 200:
        items = items[-200:]
    _write_json(ops_path, {"schema": "vouchers_redeemed_v1", "items": items})

    return {"ok": True, "season_id": season_id, "day_id": day_id, "voucher_id": vid, "amount": int(amount)}
