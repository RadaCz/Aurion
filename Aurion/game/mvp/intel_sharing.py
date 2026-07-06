from __future__ import annotations

from typing import Any, Dict, Iterable, List, Sequence, Set, Tuple


def _as_str_list(v: Any) -> List[str]:
    if not isinstance(v, list):
        return []
    out: List[str] = []
    for x in v:
        if isinstance(x, str):
            out.append(x)
    return out


def _share_enabled(cfg: Dict[str, Any] | None) -> bool:
    if not isinstance(cfg, dict):
        return False
    intel = cfg.get("intel")
    if not isinstance(intel, dict):
        return False
    v = intel.get("share_alliance_scans")
    return bool(v is True)


def _intel_cfg(cfg: Dict[str, Any] | None) -> Dict[str, Any]:
    if not isinstance(cfg, dict):
        return {}
    intel = cfg.get("intel")
    if not isinstance(intel, dict):
        return {}
    return intel


def _role_list(intel_cfg: Dict[str, Any], key: str) -> List[str]:
    v = intel_cfg.get(key)
    if not isinstance(v, list):
        return []
    out: List[str] = []
    for x in v:
        if isinstance(x, str) and x:
            out.append(x)
    out.sort()
    return out


def _player_alliance_id(*, player_id: str, alliances_doc: Dict[str, Any] | None) -> str:
    if not player_id or not isinstance(alliances_doc, dict):
        return ""
    # Preferred: member_of mapping (alliances_v0)
    mo = alliances_doc.get("member_of")
    if isinstance(mo, dict):
        tag = str(mo.get(str(player_id)) or "").strip()
        if tag:
            return tag
    amap = alliances_doc.get("alliances")
    if not isinstance(amap, dict):
        return ""
    for aid in sorted([str(k) for k in amap.keys()]):
        a = amap.get(aid)
        if not isinstance(a, dict):
            continue
        members = a.get("members")
        if isinstance(members, dict) and str(player_id) in members:
            return str(aid)
        if isinstance(members, list) and str(player_id) in [str(x) for x in members if str(x)]:
            return str(aid)
    return ""


def _alliance_member_ids(*, alliance_id: str, alliances_doc: Dict[str, Any] | None) -> List[str]:
    if not alliance_id or not isinstance(alliances_doc, dict):
        return []
    amap = alliances_doc.get("alliances")
    if not isinstance(amap, dict):
        return []
    a = amap.get(str(alliance_id))
    if not isinstance(a, dict):
        return []
    members = a.get("members")
    if isinstance(members, dict):
        ids = [str(k) for k in members.keys()]
        ids.sort()
        return ids
    if isinstance(members, list):
        ids = [str(x) for x in members if str(x)]
        ids.sort()
        return ids
    return []


def _member_role(*, alliance_id: str, member_id: str, alliances_doc: Dict[str, Any] | None) -> str:
    if not alliance_id or not member_id or not isinstance(alliances_doc, dict):
        return ""
    amap = alliances_doc.get("alliances")
    if not isinstance(amap, dict):
        return ""
    a = amap.get(str(alliance_id))
    if not isinstance(a, dict):
        return ""
    roles = a.get("roles")
    if not isinstance(roles, dict):
        return ""
    r = roles.get(str(member_id))
    return str(r or "member")


def compute_visible_sets(
    *,
    player_id: str,
    players_doc: Dict[str, Any] | None,
    alliances_doc: Dict[str, Any] | None,
    world_config: Dict[str, Any] | None,
) -> Tuple[Set[str], Set[str]]:
    """Compute fog-of-war visibility sets.

    Contract
      Inputs:
        player_id: str (1..1) non-empty
        players_doc: dict (0..1)
        alliances_doc: dict (0..1)
        world_config: dict (0..1)

      Outputs:
        (seen_set, scanned_set): tuple[set[str], set[str]]

    Determinism:
      Deterministic given inputs. Uses sorted() for all dict traversals.
    """

    seen_set: Set[str] = set()
    scanned_set: Set[str] = set()
    if not player_id or not isinstance(players_doc, dict):
        return seen_set, scanned_set

    pmap = players_doc.get("players")
    if not isinstance(pmap, dict):
        return seen_set, scanned_set

    p = pmap.get(str(player_id))
    if isinstance(p, dict):
        seen_set = set(_as_str_list(p.get("seen_tiles")))
        scanned_set = set(_as_str_list(p.get("scanned_tiles")))

    if not _share_enabled(world_config):
        return seen_set, scanned_set

    intel_cfg = _intel_cfg(world_config)
    share_requires_roles = set(_role_list(intel_cfg, "share_requires_roles"))
    share_visible_to_roles = set(_role_list(intel_cfg, "share_visible_to_roles"))

    aid = _player_alliance_id(player_id=str(player_id), alliances_doc=alliances_doc)
    if not aid:
        return seen_set, scanned_set

    # Recipient role gate: if configured, only some roles may receive shared intel.
    if share_visible_to_roles:
        rrole = _member_role(alliance_id=aid, member_id=str(player_id), alliances_doc=alliances_doc)
        if rrole and rrole not in share_visible_to_roles:
            return seen_set, scanned_set

    for mid in _alliance_member_ids(alliance_id=aid, alliances_doc=alliances_doc):
        # Contributor role gate: if configured, only some roles contribute intel.
        if share_requires_roles:
            mrole = _member_role(alliance_id=aid, member_id=str(mid), alliances_doc=alliances_doc)
            if mrole and mrole not in share_requires_roles:
                continue
        mp = pmap.get(str(mid))
        if not isinstance(mp, dict):
            continue
        for k in _as_str_list(mp.get("seen_tiles")):
            seen_set.add(k)
        for k in _as_str_list(mp.get("scanned_tiles")):
            scanned_set.add(k)

    return seen_set, scanned_set
