from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Mapping, Optional


def _split_mintable(items: Dict[str, int]) -> tuple[Dict[str, int], Dict[str, int]]:
    """Split items into (mintable, addable).

    Mintable here means items that are SSOT-gated via minting rules:
      - dungeon keys (key/dungeon_t*)
      - blueprints (bp/*)

    All other items are treated as regular inventory adds.
    """

    mintable: Dict[str, int] = {}
    addable: Dict[str, int] = {}
    for iid, qty in sorted(items.items(), key=lambda kv: kv[0]):
        item_id = str(iid)
        q = int(qty or 0)
        if q <= 0:
            continue
        if item_id.startswith("key/dungeon_t") or item_id.startswith("bp/"):
            mintable[item_id] = q
        else:
            addable[item_id] = q
    return mintable, addable


def _read_json(path: Path) -> Dict[str, Any]:
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
        raise AssertionError("UX_REWARDS_READ_JSON_FAILED") from e
    return obj if isinstance(obj, dict) else {}


def _load_rewards(repo_root: Path, rel: str, schema: str) -> Dict[str, Any]:
    p = repo_root / "game" / "content" / "ux" / rel
    obj = _read_json(p) if p.exists() else {}
    if not isinstance(obj, dict) or str(obj.get("schema") or "") != schema:
        return {"schema": schema}
    return obj


def _sorted_items_map(m: Mapping[str, Any]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for k in sorted(m.keys(), key=lambda x: str(x)):
        try:
            v = int(m.get(k) or 0)
        except (ValueError, TypeError):
            v = 0
        if v > 0:
            out[str(k)] = v
    return out


def _mint_source_for_onboarding(step_id: str) -> tuple[str, str]:
    """Return (source, source_ref_prefix) for mintable rewards."""
    sid = str(step_id)
    if sid == "step_first_expedition":
        return "expedition", "ux:onboarding"
    raise AssertionError("UX_REWARD_MINT_SOURCE_UNKNOWN")


def _mint_source_for_objective(kind: str, obj_id: str) -> tuple[str, str]:
    k = str(kind)
    oid = str(obj_id)
    if k == "daily" and oid == "daily_expedition":
        return "expedition", "ux:objective"
    raise AssertionError("UX_OBJECTIVE_MINT_SOURCE_UNKNOWN")


def claim_onboarding_reward(
    *,
    workdir: str,
    repo_root: Path,
    players: Dict[str, Any],
    player_id: str,
    step_id: str,
    tick: int,
) -> Optional[Dict[str, Any]]:
    """Claim onboarding reward for a completed step.

    Truth change: updates items.json (fungible inventory) and records claimed flags under players.json.
    This is gated by caller; no gating logic here.
    """
    rewards = _load_rewards(repo_root, "onboarding_rewards_v1.json", "onboarding_rewards_v1")
    rmap = rewards.get("rewards")
    if not isinstance(rmap, dict):
        return None
    raw = rmap.get(str(step_id))
    if not isinstance(raw, dict) or not raw:
        return None
    items = _sorted_items_map(raw)
    if not items:
        return None

    pmap = players.get("players")
    if not isinstance(pmap, dict):
        return None
    pdoc = pmap.get(str(player_id))
    if not isinstance(pdoc, dict):
        return None
    ux = pdoc.get("ux")
    if not isinstance(ux, dict):
        ux = {}
        pdoc["ux"] = ux
    rw = ux.get("rewards")
    if not isinstance(rw, dict):
        rw = {"schema": "ux_rewards_state_v1", "onboarding": {}, "daily": {}, "weekly": {}}
        ux["rewards"] = rw
    ob = rw.get("onboarding")
    if not isinstance(ob, dict):
        ob = {}
        rw["onboarding"] = ob
    if bool(ob.get(str(step_id), False)):
        return None
    ob[str(step_id)] = True
    ob[str(step_id) + "_tick"] = int(tick)

    from game.mvp.items import add_items

    mintable, addable = _split_mintable(items)
    if mintable:
        # Onboarding mintables are only granted on expedition-related step.
        # Source is set to "expedition" to comply with SSOT mint gates.
        from game.mvp.minting import mint_items

        mint_items(
            workdir=str(workdir),
            player_id=str(player_id),
            items=dict(mintable),
            source="expedition",
            source_ref=f"ux:onboarding:{str(step_id)}",
            tick=int(tick),
        )
    if addable:
        add_items(workdir=str(workdir), player_id=str(player_id), items=dict(addable))
    return {
        "type": "QUEST_REWARD_CLAIMED",
        "payload": {"player_id": str(player_id), "quest_id": str(step_id), "reward": items},
    }


def claim_objective_reward(
    *,
    workdir: str,
    repo_root: Path,
    players: Dict[str, Any],
    player_id: str,
    kind: str,  # "daily" | "weekly"
    obj_id: str,
    tick: int,
    day_or_week_idx: int,
) -> Optional[Dict[str, Any]]:
    rewards = _load_rewards(repo_root, "objectives_rewards_v1.json", "objectives_rewards_v1")
    rmap = rewards.get(str(kind))
    if not isinstance(rmap, dict):
        return None
    raw = rmap.get(str(obj_id))
    if not isinstance(raw, dict) or not raw:
        return None
    items = _sorted_items_map(raw)
    if not items:
        return None

    pmap = players.get("players")
    if not isinstance(pmap, dict):
        return None
    pdoc = pmap.get(str(player_id))
    if not isinstance(pdoc, dict):
        return None
    ux = pdoc.get("ux")
    if not isinstance(ux, dict):
        ux = {}
        pdoc["ux"] = ux
    rw = ux.get("rewards")
    if not isinstance(rw, dict):
        rw = {"schema": "ux_rewards_state_v1", "onboarding": {}, "daily": {}, "weekly": {}}
        ux["rewards"] = rw
    bucket = rw.get(str(kind))
    if not isinstance(bucket, dict):
        bucket = {}
        rw[str(kind)] = bucket
    key = f"{obj_id}|{int(day_or_week_idx)}"
    if bool(bucket.get(key, False)):
        return None
    bucket[key] = True
    bucket[key + "_tick"] = int(tick)

    from game.mvp.items import add_items

    mintable, addable = _split_mintable(items)
    if mintable:
        # Only daily_expedition mints keys; keep source compliant.
        from game.mvp.minting import mint_items

        src = "expedition" if str(obj_id) == "daily_expedition" else "season_reward"
        mint_items(
            workdir=str(workdir),
            player_id=str(player_id),
            items=dict(mintable),
            source=str(src),
            source_ref=f"ux:{kind}:{str(obj_id)}:{int(day_or_week_idx)}",
            tick=int(tick),
        )
    if addable:
        add_items(workdir=str(workdir), player_id=str(player_id), items=dict(addable))
    return {
        "type": "QUEST_REWARD_CLAIMED",
        "payload": {"player_id": str(player_id), "quest_id": f"{kind}:{obj_id}", "reward": items},
    }
