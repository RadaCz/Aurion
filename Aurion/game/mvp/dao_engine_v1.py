from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Tuple


DAO_STATE_FILENAME = "dao_state_v1.json"


def _canonical_json_dumps(obj: Any) -> str:
    # Deterministic JSON (UTF-8), no whitespace, stable key ordering.
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _sha256_hex(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(str(tmp), str(path))


def _dao_path(workdir: Path) -> Path:
    return workdir / "ops" / DAO_STATE_FILENAME


def load_dao_state(*, workdir: Path) -> Dict[str, Any]:
    """
    Load DAO state from workdir/ops/dao_state_v1.json.
    If missing, returns a deterministic empty structure.
    """
    path = _dao_path(workdir)
    if not path.exists():
        return {"schema": "dao_state_v1", "proposals": [], "votes": {}}
    raw = path.read_text(encoding="utf-8")
    data = json.loads(raw)
    if not isinstance(data, dict):
        return {"schema": "dao_state_v1", "proposals": [], "votes": {}}
    if data.get("schema") != "dao_state_v1":
        data["schema"] = "dao_state_v1"
    if not isinstance(data.get("proposals"), list):
        data["proposals"] = []
    if not isinstance(data.get("votes"), dict):
        data["votes"] = {}
    return data


def save_dao_state(*, workdir: Path, state: Dict[str, Any]) -> None:
    txt = _canonical_json_dumps(state)
    _atomic_write_text(_dao_path(workdir), txt)


def list_proposals(*, workdir: Path) -> List[Dict[str, Any]]:
    state = load_dao_state(workdir=workdir)
    props = state.get("proposals", [])
    if not isinstance(props, list):
        return []
    def key(p: Dict[str, Any]) -> Tuple[int, str]:
        t = p.get("created_tick")
        if not isinstance(t, int):
            t = 0
        pid = p.get("id")
        if not isinstance(pid, str):
            pid = ""
        return (t, pid)
    return sorted([p for p in props if isinstance(p, dict)], key=key)


def propose(
    *,
    workdir: Path,
    player_id: str,
    tick: int,
    title: str,
    body: str,
    kind: str,
    payload: Dict[str, Any],
) -> Dict[str, Any]:
    state = load_dao_state(workdir=workdir)
    seed = _canonical_json_dumps(
        {"tick": tick, "player_id": player_id, "title": title, "body": body, "kind": kind, "payload": payload}
    )
    pid = "p_" + _sha256_hex(seed)[:16]
    proposal = {
        "id": pid,
        "created_tick": tick,
        "player_id": player_id,
        "title": title,
        "body": body,
        "kind": kind,
        "payload": payload,
        "status": "open",
    }
    proposals = state.get("proposals")
    if not isinstance(proposals, list):
        proposals = []
        state["proposals"] = proposals
    for p in proposals:
        if isinstance(p, dict) and p.get("id") == pid:
            return p
    proposals.append(proposal)
    save_dao_state(workdir=workdir, state=state)
    return proposal


def vote(
    *,
    workdir: Path,
    player_id: str,
    proposal_id: str,
    choice: str,
) -> Dict[str, Any]:
    if choice not in ("yes", "no", "abstain"):
        raise ValueError("invalid choice")
    state = load_dao_state(workdir=workdir)
    votes = state.get("votes")
    if not isinstance(votes, dict):
        votes = {}
        state["votes"] = votes
    pv = votes.get(proposal_id)
    if not isinstance(pv, dict):
        pv = {}
        votes[proposal_id] = pv
    pv[player_id] = choice
    save_dao_state(workdir=workdir, state=state)
    return tally_votes(workdir=workdir, proposal_id=proposal_id)


def tally_votes(*, workdir: Path, proposal_id: str) -> Dict[str, Any]:
    state = load_dao_state(workdir=workdir)
    votes = state.get("votes", {})
    pv = votes.get(proposal_id, {})
    yes = 0
    no = 0
    abstain = 0
    if isinstance(pv, dict):
        for k in sorted(pv.keys()):
            v = pv.get(k)
            if v == "yes":
                yes += 1
            elif v == "no":
                no += 1
            elif v == "abstain":
                abstain += 1
    return {"proposal_id": proposal_id, "yes": yes, "no": no, "abstain": abstain, "total": yes + no + abstain}


def _dao_effects_path(workdir: Path) -> Path:
    return workdir / "ops" / "dao_effects_v1.json"


def load_dao_effects(*, workdir: Path) -> Dict[str, Any]:
    """Load applied DAO effects.

    Stored as workdir/ops/dao_effects_v1.json. Missing file yields empty structure.
    """
    p = _dao_effects_path(workdir)
    if not p.exists():
        return {"schema": "dao_effects_v1", "applied": [], "effective_params": {}}
    raw = p.read_text(encoding="utf-8")
    data = json.loads(raw)
    if not isinstance(data, dict):
        return {"schema": "dao_effects_v1", "applied": [], "effective_params": {}}
    if data.get("schema") != "dao_effects_v1":
        data["schema"] = "dao_effects_v1"
    if not isinstance(data.get("applied"), list):
        data["applied"] = []
    if not isinstance(data.get("effective_params"), dict):
        data["effective_params"] = {}
    return data


def save_dao_effects(*, workdir: Path, effects: Dict[str, Any]) -> None:
    txt = _canonical_json_dumps(effects)
    _atomic_write_text(_dao_effects_path(workdir), txt)


def apply_passed_param_proposals(*, workdir: Path, current_tick: int) -> Dict[str, Any]:
    """Apply passing DAO proposals (kind='params') into a deterministic params bag.

    Rule: A proposal passes if yes > no and total_votes > 0.
    Effects are appended to dao_effects_v1.json and proposals get status='applied'.

    Returns a summary:
      {"applied": [proposal_id...], "effective_params": {...}}
    """
    state = load_dao_state(workdir=workdir)
    proposals = state.get("proposals")
    if not isinstance(proposals, list):
        proposals = []
        state["proposals"] = proposals

    effects = load_dao_effects(workdir=workdir)
    effective = effects.get("effective_params")
    if not isinstance(effective, dict):
        effective = {}
        effects["effective_params"] = effective

    applied_ids: List[str] = []
    # Stable processing order: created_tick then id.
    for p in list_proposals(workdir=workdir):
        pid = p.get("id")
        if not isinstance(pid, str) or not pid:
            continue
        if str(p.get("status") or "open") != "open":
            continue
        if str(p.get("kind") or "") != "params":
            continue
        tally = tally_votes(workdir=workdir, proposal_id=pid)
        yes = int(tally.get("yes") or 0)
        no = int(tally.get("no") or 0)
        total = int(tally.get("total") or 0)
        if total <= 0 or yes <= no:
            continue

        payload = p.get("payload")
        if not isinstance(payload, dict):
            payload = {}

        # Merge payload into effective params deterministically.
        for k in sorted(payload.keys()):
            effective[str(k)] = payload.get(k)

        # Mark proposal status in state list.
        for pp in proposals:
            if isinstance(pp, dict) and pp.get("id") == pid:
                pp["status"] = "applied"
                pp["applied_tick"] = int(current_tick)
                break

        applied_ids.append(pid)
        effects_applied = effects.get("applied")
        if not isinstance(effects_applied, list):
            effects_applied = []
            effects["applied"] = effects_applied
        effects_applied.append({
            "proposal_id": pid,
            "applied_tick": int(current_tick),
            "kind": "params",
            "payload": payload,
        })

    save_dao_state(workdir=workdir, state=state)
    save_dao_effects(workdir=workdir, effects=effects)
    return {"applied": applied_ids, "effective_params": effective}


def get_effective_params(*, workdir: Path) -> Dict[str, Any]:
    eff = load_dao_effects(workdir=workdir).get("effective_params")
    if not isinstance(eff, dict):
        return {}
    # Ensure stable keys
    return {str(k): eff.get(k) for k in sorted(eff.keys())}


def apply_effective_params_to_world(*, workdir: Path, current_tick: int, allow_empty: bool = False) -> Dict[str, Any]:
    """Apply effective DAO params into world.json (explicit, gated elsewhere).

    This is *not* automatic governance. It is an explicit action that writes to world state
    so gameplay reads a single source of truth. Only keys present in effective_params are
    written. If effective_params is empty, this is a no-op unless allow_empty=True.

    Returns a summary suitable for UI/ops.
    """
    from game.mvp.world_state import load_world, save_world

    eff = get_effective_params(workdir=workdir)
    if not eff and not allow_empty:
        return {"ok": True, "changed": False, "reason": "no_effective_params"}

    world = load_world(workdir=workdir)
    params = world.get("params")
    if not isinstance(params, dict):
        params = {}

    changed_keys = []
    for k in sorted(eff.keys()):
        v = eff.get(k)
        if params.get(k) != v:
            params[k] = v
            changed_keys.append(k)

    if not changed_keys and not allow_empty:
        return {"ok": True, "changed": False, "reason": "already_applied"}

    world["params"] = params

    dao_meta = world.get("dao")
    if not isinstance(dao_meta, dict):
        dao_meta = {}
    applied = dao_meta.get("applied_params")
    if not isinstance(applied, list):
        applied = []
    applied.append({
        "tick": int(current_tick),
        "changed_keys": changed_keys,
    })
    dao_meta["applied_params"] = applied
    world["dao"] = dao_meta

    save_world(workdir=workdir, world=world)
    return {"ok": True, "changed": True, "changed_keys": changed_keys, "tick": int(current_tick)}
