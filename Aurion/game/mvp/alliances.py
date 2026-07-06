from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from game.mvp.activity import append_event
from game.mvp.ledger import append_entry as append_ledger_entry


@dataclass
class AllianceError(Exception):
    code: str
    detail: str = ""

    def __str__(self) -> str:
        return f"{self.code}: {self.detail}" if self.detail else self.code


_TAG_RE = re.compile(r"^[A-Z0-9]{2,5}$")


def _read_json(p: Path, default: Any) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return default


def _write_json_atomic(p: Path, obj: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    try:
        from aurion_core.canonical_json import canonical_dumps
        tmp.write_text(canonical_dumps(obj) + "\n", encoding="utf-8")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        tmp.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(p)


def _path(workdir: str) -> Path:
    return Path(workdir) / "alliances.json"


def _world_path(workdir: str) -> Path:
    return Path(workdir) / "world.json"


def _get_tick(workdir: str) -> int:
    w = _read_json(_world_path(workdir), {"tick": 0})
    try:
        return int(w.get("tick") or 0)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return 0

def _int0(v: object) -> int:
    """Parse int or return 0 (deterministic, no silent pass)."""
    try:
        return int(v)  # type: ignore[arg-type]
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return 0



def _norm_tag(tag: Any) -> str:
    return str(tag or "").strip().upper()


def _validate_tag(tag: str) -> None:
    if not tag:
        raise AllianceError("missing_tag")
    if not _TAG_RE.fullmatch(tag):
        raise AllianceError("bad_tag", "tag must be 2-5 chars A-Z0-9")


def _validate_name(name: str) -> None:
    if not name:
        raise AllianceError("missing_name")
    if len(name) < 3 or len(name) > 32:
        raise AllianceError("bad_name_length", "name must be 3-32 chars")




def _load_alliance_cfg(workdir: str) -> Dict[str, Any]:
    """Load alliance config from world_config.json (OPS-only knobs, deterministic).

    Defaults:
      require_invite: False
      invite_roles: ["leader","officer"]
      invite_ttl_ticks: 600
      max_pending_invites: 50
    """
    try:
        from game.mvp.world_config import load_world_config
        cfg = load_world_config(str(workdir))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        cfg = {}
    a = (cfg.get("alliance") or {}) if isinstance(cfg, dict) else {}
    if not isinstance(a, dict):
        a = {}
    # normalize
    require_invite = bool(a.get("require_invite"))
    roles = a.get("invite_roles")
    if not isinstance(roles, list):
        roles = ["leader", "officer"]
    invite_roles = sorted([str(x) for x in roles if str(x)])
    try:
        invite_ttl_ticks = int(a.get("invite_ttl_ticks") or 600)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        invite_ttl_ticks = 600
    if invite_ttl_ticks <= 0:
        invite_ttl_ticks = 600
    try:
        max_pending = int(a.get("max_pending_invites") or 50)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        max_pending = 50
    if max_pending <= 0:
        max_pending = 50
    return {
        "require_invite": require_invite,
        "invite_roles": invite_roles,
        "invite_ttl_ticks": int(invite_ttl_ticks),
        "max_pending_invites": int(max_pending),
    }
def load_alliances(workdir: str) -> Dict[str, Any]:
    return _read_json(_path(workdir), {"schema_version": 1, "schema": "alliances_v0", "alliances": {}, "member_of": {}})


def save_alliances(workdir: str, doc: Dict[str, Any]) -> None:
    if not isinstance(doc, dict):
        doc = {"schema_version": 1, "schema": "alliances_v0", "alliances": {}, "member_of": {}}
    doc.setdefault("schema_version", 1)
    doc.setdefault("schema", "alliances_v0")
    doc.setdefault("alliances", {})
    doc.setdefault("member_of", {})
    _write_json_atomic(_path(workdir), doc)


def get_member_tag(workdir: str, player_id: str) -> Optional[str]:
    doc = load_alliances(workdir)
    mo = doc.get("member_of") if isinstance(doc, dict) else {}
    if not isinstance(mo, dict):
        return None
    tag = str(mo.get(str(player_id)) or "").strip()
    return tag or None


def create_alliance(workdir: str, *, player_id: str, tag: Any, name: Any, max_members: int = 50, client_request_id: Optional[str] = None) -> Dict[str, Any]:
    pid = str(player_id or "").strip()
    if not pid:
        raise AllianceError("missing_player_id")
    t = _norm_tag(tag)
    n = str(name or "").strip()
    _validate_tag(t)
    _validate_name(n)

    doc = load_alliances(workdir)
    if not isinstance(doc, dict):
        doc = {"schema": "alliances_v0", "alliances": {}, "member_of": {}}
    alliances = doc.get("alliances")
    if not isinstance(alliances, dict):
        alliances = {}
        doc["alliances"] = alliances
    mo = doc.get("member_of")
    if not isinstance(mo, dict):
        mo = {}
        doc["member_of"] = mo

    # Idempotency check via activity_events.jsonl (before validation)
    if client_request_id:
        from game.mvp.activity import _tail_lines, _activity_path
        events_path = _activity_path(workdir)
        if events_path.exists():
            lines = _tail_lines(events_path, max_bytes=100_000)
            for line in reversed(lines[-200:]):  # Check last 200 events
                if not line.strip():
                    continue
                try:
                    ev = json.loads(line)
                    if isinstance(ev, dict):
                        from game.mvp.event_types import ALLIANCE_CREATED
                        if ev.get("type") == ALLIANCE_CREATED and ev.get("player_id") == pid:
                            payload = ev.get("payload") or {}
                            if payload.get("tag") == t and payload.get("name") == n:
                                # Check if client_request_id matches (if stored)
                                if payload.get("client_request_id") == client_request_id:
                                    return {"ok": True, "idempotent": True, "tag": t, "name": n}
                except (json.JSONDecodeError, ValueError, TypeError, KeyError) as e:
                    raise AssertionError("ALLIANCE_EVENT_PARSE_FAILED") from e

    if t in alliances:
        raise AllianceError("tag_taken")
    if str(pid) in mo and str(mo.get(str(pid)) or "").strip():
        raise AllianceError("already_in_alliance")

    tick = _get_tick(workdir)
    # KROK 27: Store joined_tick for creator (leader)
    members_meta = {
        pid: {
            "role": "leader",
            "joined_tick": int(tick)
        }
    }
    # KROK 51: Initialize alliance with objective_v1 structure
    alliances[t] = {
        "name": n,
        "members": [pid],
        "max_members": int(max_members),
        "roles": {pid: "leader"},
        "members_meta": members_meta,
        "objectives": [],  # KROK 51: Will contain objective_v1 entries
        "objective_v1": {  # KROK 51: Weekly objective tracking
            "current_objective": None,
            "progress": {},  # event_type -> count
            "reward_split": {},  # player_id -> participation_count
            "last_reset_tick": int(tick),
        },
        "created_by": pid,
        "created_tick": int(tick),
        "invites": {},
    }
    mo[pid] = t
    save_alliances(workdir, doc)
    event_payload = {"tag": t, "name": n}  # KROK 27: payload.tag is guaranteed
    if client_request_id:
        event_payload["client_request_id"] = client_request_id
    from game.mvp.event_types import ALLIANCE_CREATED
    append_event(workdir, event_type=ALLIANCE_CREATED, tick=tick, player_id=pid, payload=event_payload)

    return {"ok": True, "tag": t, "name": n}


def join_alliance(workdir: str, *, player_id: str, tag: Any, client_request_id: Optional[str] = None) -> Dict[str, Any]:
    pid = str(player_id or "").strip()
    if not pid:
        raise AllianceError("missing_player_id")
    t = _norm_tag(tag)
    _validate_tag(t)

    doc = load_alliances(workdir)
    alliances = doc.get("alliances") if isinstance(doc, dict) else {}
    mo = doc.get("member_of") if isinstance(doc, dict) else {}
    if not isinstance(alliances, dict) or not isinstance(mo, dict):
        raise AllianceError("bad_state")

    # Idempotency check via activity_events.jsonl (before validation)
    if client_request_id:
        from game.mvp.activity import _tail_lines, _activity_path
        events_path = _activity_path(workdir)
        if events_path.exists():
            lines = _tail_lines(events_path, max_bytes=100_000)
            for line in reversed(lines[-200:]):  # Check last 200 events
                if not line.strip():
                    continue
                try:
                    ev = json.loads(line)
                    if isinstance(ev, dict):
                        from game.mvp.event_types import ALLIANCE_JOINED
                        if ev.get("type") == ALLIANCE_JOINED and ev.get("player_id") == pid:
                            payload = ev.get("payload") or {}
                            if payload.get("tag") == t:
                                if payload.get("client_request_id") == client_request_id:
                                    return {"ok": True, "idempotent": True, "tag": t}
                except (json.JSONDecodeError, ValueError, TypeError, KeyError) as e:
                    raise AssertionError("ALLIANCE_EVENT_PARSE_FAILED") from e

    if str(pid) in mo and str(mo.get(str(pid)) or "").strip():
        if str(mo.get(str(pid)) or "").strip() == t:
            return {"ok": True, "already": True, "tag": t}
        raise AllianceError("already_in_alliance")

    a = alliances.get(t)
    if not isinstance(a, dict):
        raise AllianceError("alliance_not_found")
    cfg = _load_alliance_cfg(workdir)
    require_invite = bool(cfg.get("require_invite"))
    invites = a.get("invites") if isinstance(a.get("invites"), dict) else {}
    if require_invite:
        if not isinstance(invites, dict) or str(pid) not in invites:
            raise AllianceError("invite_required")
        inv = invites.get(str(pid))
        if not isinstance(inv, dict):
            raise AllianceError("invite_required")
        tick_now = _get_tick(workdir)
        expires_tick = int(inv.get("expires_tick") or 0)
        if expires_tick > 0 and int(tick_now) > int(expires_tick):
            # expire invite deterministically
            try:
                del invites[str(pid)]
                a["invites"] = invites
                alliances[t] = a
                save_alliances(workdir, doc)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                raise AssertionError("ALLIANCE_SAVE_FAILED") from e
            try:
                from game.mvp.event_types import ALLIANCE_INVITE_EXPIRED
                append_event(workdir, event_type=ALLIANCE_INVITE_EXPIRED, tick=int(tick_now), player_id=str(pid), payload={"tag": t})
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                raise AssertionError("ALLIANCE_INVITE_EXPIRED_EVENT_FAILED") from e
            raise AllianceError("invite_expired")
    mem = a.get("members") if isinstance(a.get("members"), list) else []
    mem2 = [str(x) for x in mem if str(x)]
    if pid in mem2:
        mo[pid] = t
        save_alliances(workdir, doc)
        return {"ok": True, "already": True, "tag": t}

    max_members = int(a.get("max_members") or 50)
    if len(mem2) >= max_members:
        raise AllianceError("alliance_full")

    mem2.append(pid)
    mem2 = sorted(set(mem2))
    # consume invite (if present)
    try:
        if isinstance(invites, dict) and pid in invites:
            del invites[pid]
            a["invites"] = invites
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        raise AssertionError("ALLIANCE_INVITES_LOAD_FAILED") from e
    a["members"] = mem2
    roles = a.get("roles") if isinstance(a.get("roles"), dict) else {}
    roles[pid] = roles.get(pid) or "member"
    a["roles"] = roles
    # KROK 27: Store joined_tick for each member
    members_meta = a.get("members_meta") if isinstance(a.get("members_meta"), dict) else {}
    if not isinstance(members_meta, dict):
        members_meta = {}
    tick = _get_tick(workdir)
    members_meta[pid] = {
        "role": roles.get(pid) or "member",
        "joined_tick": int(tick)
    }
    a["members_meta"] = members_meta
    alliances[t] = a
    mo[pid] = t
    save_alliances(workdir, doc)

    event_payload = {"tag": t}  # KROK 27: payload.tag is guaranteed
    if client_request_id:
        event_payload["client_request_id"] = client_request_id
    from game.mvp.event_types import ALLIANCE_JOINED
    append_event(workdir, event_type=ALLIANCE_JOINED, tick=tick, player_id=pid, payload=event_payload, targets=mem2)

    return {"ok": True, "tag": t}


def leave_alliance(workdir: str, *, player_id: str, client_request_id: Optional[str] = None) -> Dict[str, Any]:
    pid = str(player_id or "").strip()
    if not pid:
        raise AllianceError("missing_player_id")

    doc = load_alliances(workdir)
    alliances = doc.get("alliances") if isinstance(doc, dict) else {}
    mo = doc.get("member_of") if isinstance(doc, dict) else {}
    if not isinstance(alliances, dict) or not isinstance(mo, dict):
        raise AllianceError("bad_state")

    tag = str(mo.get(pid) or "").strip()
    if not tag:
        # Idempotency: if already left and client_request_id matches, return idempotent
        if client_request_id:
            from game.mvp.activity import _tail_lines, _activity_path
            events_path = _activity_path(workdir)
            if events_path.exists():
                lines = _tail_lines(events_path, max_bytes=100_000)
                for line in reversed(lines[-200:]):  # Check last 200 events
                    if not line.strip():
                        continue
                    try:
                        ev = json.loads(line)
                        if isinstance(ev, dict):
                            from game.mvp.event_types import ALLIANCE_LEFT
                            if ev.get("type") == ALLIANCE_LEFT and ev.get("player_id") == pid:
                                payload = ev.get("payload") or {}
                                if payload.get("client_request_id") == client_request_id:
                                    return {"ok": True, "idempotent": True, "left": False}
                    except (json.JSONDecodeError, ValueError, TypeError, KeyError) as e:
                        raise AssertionError("ALLIANCE_LEFT_EVENT_PARSE_FAILED") from e
        return {"ok": True, "left": False}

    # Idempotency check via activity_events.jsonl (before processing)
    if client_request_id:
        from game.mvp.activity import _tail_lines, _activity_path
        events_path = _activity_path(workdir)
        if events_path.exists():
            lines = _tail_lines(events_path, max_bytes=100_000)
            for line in reversed(lines[-200:]):  # Check last 200 events
                if not line.strip():
                    continue
                try:
                    ev = json.loads(line)
                    if isinstance(ev, dict):
                        from game.mvp.event_types import ALLIANCE_LEFT
                        if ev.get("type") == ALLIANCE_LEFT and ev.get("player_id") == pid:
                            payload = ev.get("payload") or {}
                            if payload.get("tag") == tag and payload.get("client_request_id") == client_request_id:
                                return {"ok": True, "idempotent": True, "left": True, "tag": tag}
                except (json.JSONDecodeError, ValueError, TypeError, KeyError) as e:
                    raise AssertionError("ALLIANCE_LEFT_EVENT_PARSE_FAILED") from e

    a = alliances.get(tag)
    mem2: List[str] = []
    if isinstance(a, dict):
        mem = a.get("members") if isinstance(a.get("members"), list) else []
        mem2 = sorted([str(x) for x in mem if str(x) and str(x) != pid])
        a["members"] = mem2
        roles = a.get("roles") if isinstance(a.get("roles"), dict) else {}
        roles.pop(pid, None)
        a["roles"] = roles
        # KROK 27: Remove from members_meta
        members_meta = a.get("members_meta") if isinstance(a.get("members_meta"), dict) else {}
        if isinstance(members_meta, dict):
            members_meta.pop(pid, None)
            a["members_meta"] = members_meta
        alliances[tag] = a
        if len(mem2) == 0:
            try:
                del alliances[tag]
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                raise AssertionError("ALLIANCE_DELETE_FAILED") from e

    try:
        del mo[pid]
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        mo[pid] = ""

    save_alliances(workdir, doc)

    tick = _get_tick(workdir)
    event_payload = {"tag": tag}  # KROK 27: payload.tag is guaranteed
    if client_request_id:
        event_payload["client_request_id"] = client_request_id
    from game.mvp.event_types import ALLIANCE_LEFT
    append_event(workdir, event_type=ALLIANCE_LEFT, tick=tick, player_id=pid, payload=event_payload, targets=mem2)

    return {"ok": True, "left": True, "tag": tag}


def roster(workdir: str, *, tag: str) -> List[str]:
    doc = load_alliances(workdir)
    alliances = doc.get("alliances") if isinstance(doc, dict) else {}
    if not isinstance(alliances, dict):
        return []
    a = alliances.get(tag)
    if not isinstance(a, dict):
        return []
    mem = a.get("members") if isinstance(a.get("members"), list) else []
    return sorted([str(x) for x in mem if str(x)])


def set_member_role(workdir: str, *, actor_id: str, member_id: str, role: str) -> Dict[str, Any]:
    doc = load_alliances(workdir)
    mo = doc.get("member_of") if isinstance(doc, dict) else {}
    if not isinstance(mo, dict):
        raise AllianceError("bad_state")
    tag = str(mo.get(actor_id) or "")
    if not tag or tag != str(mo.get(member_id) or ""):
        raise AllianceError("not_same_alliance")
    a = (doc.get("alliances") or {}).get(tag) if isinstance(doc.get("alliances"), dict) else None
    if not isinstance(a, dict):
        raise AllianceError("alliance_not_found")
    roles = a.get("roles") if isinstance(a.get("roles"), dict) else {}
    if roles.get(actor_id) != "leader":
        raise AllianceError("forbidden")
    roles[str(member_id)] = str(role or "member")
    a["roles"] = roles
    save_alliances(workdir, doc)
    tick = _get_tick(workdir)
    # KROK 27: payload.tag is guaranteed
    from game.mvp.event_types import ALLIANCE_ROLE_CHANGED
    append_event(workdir, event_type=ALLIANCE_ROLE_CHANGED, tick=tick, player_id=actor_id, payload={"tag": tag, "member_id": member_id, "role": role})
    return {"ok": True, "tag": tag, "member_id": member_id, "role": roles[str(member_id)]}


def kick_member(workdir: str, *, actor_id: str, member_id: str) -> Dict[str, Any]:
    """Kick a member from alliance (leader-only)."""
    doc = load_alliances(workdir)
    mo = doc.get("member_of") if isinstance(doc, dict) else {}
    if not isinstance(mo, dict):
        raise AllianceError("bad_state")
    tag = str(mo.get(actor_id) or "")
    if not tag or tag != str(mo.get(member_id) or ""):
        raise AllianceError("not_same_alliance")
    a = (doc.get("alliances") or {}).get(tag) if isinstance(doc.get("alliances"), dict) else None
    if not isinstance(a, dict):
        raise AllianceError("alliance_not_found")
    roles = a.get("roles") if isinstance(a.get("roles"), dict) else {}
    if roles.get(actor_id) != "leader":
        raise AllianceError("forbidden")
    if roles.get(member_id) == "leader":
        raise AllianceError("cannot_kick_leader")
    mem = a.get("members") if isinstance(a.get("members"), list) else []
    mem2 = sorted([str(x) for x in mem if str(x) and str(x) != member_id])
    a["members"] = mem2
    roles.pop(member_id, None)
    a["roles"] = roles
    alliances = doc.get("alliances") if isinstance(doc.get("alliances"), dict) else {}
    alliances[tag] = a
    doc["alliances"] = alliances
    try:
        del mo[member_id]
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        mo[member_id] = ""
    save_alliances(workdir, doc)
    tick = _get_tick(workdir)
    # KROK 27: payload.tag is guaranteed
    from game.mvp.event_types import ALLIANCE_KICKED
    append_event(workdir, event_type=ALLIANCE_KICKED, tick=tick, player_id=actor_id, payload={"tag": tag, "member_id": member_id}, targets=mem2)
    return {"ok": True, "tag": tag, "member_id": member_id}


def rename_alliance(workdir: str, *, actor_id: str, new_name: str) -> Dict[str, Any]:
    """Rename alliance (leader-only)."""
    doc = load_alliances(workdir)
    mo = doc.get("member_of") if isinstance(doc, dict) else {}
    if not isinstance(mo, dict):
        raise AllianceError("bad_state")
    tag = str(mo.get(actor_id) or "")
    if not tag:
        raise AllianceError("not_in_alliance")
    a = (doc.get("alliances") or {}).get(tag) if isinstance(doc.get("alliances"), dict) else None
    if not isinstance(a, dict):
        raise AllianceError("alliance_not_found")
    roles = a.get("roles") if isinstance(a.get("roles"), dict) else {}
    if roles.get(actor_id) != "leader":
        raise AllianceError("forbidden")
    _validate_name(new_name)
    old_name = a.get("name", "")
    a["name"] = str(new_name).strip()
    alliances = doc.get("alliances") if isinstance(doc.get("alliances"), dict) else {}
    alliances[tag] = a
    doc["alliances"] = alliances
    save_alliances(workdir, doc)
    tick = _get_tick(workdir)
    # KROK 27: payload.tag is guaranteed
    from game.mvp.event_types import ALLIANCE_RENAMED
    append_event(workdir, event_type=ALLIANCE_RENAMED, tick=tick, player_id=actor_id, payload={"tag": tag, "old_name": old_name, "new_name": new_name})
    return {"ok": True, "tag": tag, "name": new_name}


def transfer_leadership(workdir: str, *, actor_id: str, new_leader_id: str) -> Dict[str, Any]:
    """Transfer leadership to another member (leader-only)."""
    doc = load_alliances(workdir)
    mo = doc.get("member_of") if isinstance(doc, dict) else {}
    if not isinstance(mo, dict):
        raise AllianceError("bad_state")
    tag = str(mo.get(actor_id) or "")
    if not tag or tag != str(mo.get(new_leader_id) or ""):
        raise AllianceError("not_same_alliance")
    a = (doc.get("alliances") or {}).get(tag) if isinstance(doc.get("alliances"), dict) else None
    if not isinstance(a, dict):
        raise AllianceError("alliance_not_found")
    roles = a.get("roles") if isinstance(a.get("roles"), dict) else {}
    if roles.get(actor_id) != "leader":
        raise AllianceError("forbidden")
    mem = a.get("members") if isinstance(a.get("members"), list) else []
    if new_leader_id not in [str(x) for x in mem if str(x)]:
        raise AllianceError("member_not_found")
    roles[actor_id] = "member"
    roles[new_leader_id] = "leader"
    a["roles"] = roles
    alliances = doc.get("alliances") if isinstance(doc.get("alliances"), dict) else {}
    alliances[tag] = a
    doc["alliances"] = alliances
    save_alliances(workdir, doc)
    tick = _get_tick(workdir)
    # KROK 27: payload.tag is guaranteed
    from game.mvp.event_types import ALLIANCE_LEADER_TRANSFERRED
    append_event(workdir, event_type=ALLIANCE_LEADER_TRANSFERRED, tick=tick, player_id=actor_id, payload={"tag": tag, "new_leader_id": new_leader_id}, targets=[str(x) for x in mem if str(x)])
    return {"ok": True, "tag": tag, "new_leader_id": new_leader_id}


def alliance_treasury_deposit(workdir: str, *, player_id: str, tag: str, amount: Dict[str, int]) -> Dict[str, Any]:
    tag = _norm_tag(tag)
    if not tag:
        raise AllianceError("missing_tag")
    tx_id = f"alliance_deposit|{tag}|{_get_tick(workdir)}|{player_id}"
    append_ledger_entry(workdir, {
        "tx_id": tx_id,
        "tick": _get_tick(workdir),
        "reason": "alliance_deposit",
        "amount": dict(amount),
        "from": str(player_id),
        "to": f"alliance:{tag}",
        "category": "treasury",
        "proof_hash": None,
    })
    return {"ok": True, "tag": tag}


def alliance_treasury_withdraw(workdir: str, *, actor_id: str, tag: str, amount: Dict[str, int]) -> Dict[str, Any]:
    tag = _norm_tag(tag)
    if not tag:
        raise AllianceError("missing_tag")
    doc = load_alliances(workdir)
    a = (doc.get("alliances") or {}).get(tag) if isinstance(doc.get("alliances"), dict) else None
    if not isinstance(a, dict):
        raise AllianceError("alliance_not_found")
    roles = a.get("roles") if isinstance(a.get("roles"), dict) else {}
    if roles.get(actor_id) != "leader":
        raise AllianceError("forbidden")
    tx_id = f"alliance_withdraw|{tag}|{_get_tick(workdir)}|{actor_id}"
    append_ledger_entry(workdir, {
        "tx_id": tx_id,
        "tick": _get_tick(workdir),
        "reason": "alliance_withdraw",
        "amount": dict(amount),
        "from": f"alliance:{tag}",
        "to": str(actor_id),
        "category": "treasury",
        "proof_hash": None,
    })
    return {"ok": True, "tag": tag}


def alliance_objective_reward(workdir: str, *, tag: str, objective_id: str, amount: Dict[str, int]) -> Dict[str, Any]:
    tag = _norm_tag(tag)
    if not tag:
        raise AllianceError("missing_tag")
    tx_id = f"alliance_objective|{tag}|{objective_id}"
    append_ledger_entry(workdir, {
        "tx_id": tx_id,
        "tick": _get_tick(workdir),
        "reason": "alliance_objective",
        "amount": dict(amount),
        "from": "mint",
        "to": f"alliance:{tag}",
        "category": "objective",
        "proof_hash": None,
    })
    return {"ok": True, "tag": tag, "objective_id": objective_id}


def invite_member(workdir: str, *, actor_id: str, target_player_id: str) -> Dict[str, Any]:
    """Invite a player to your alliance (role-gated).

    Determinism: tick comes from world.json; storage is JSON in alliances.json.
    """
    actor = str(actor_id or "").strip()
    target = str(target_player_id or "").strip()
    if not actor or not target:
        raise AllianceError("missing_player_id")
    doc = load_alliances(workdir)
    mo = doc.get("member_of") if isinstance(doc, dict) else {}
    if not isinstance(mo, dict):
        raise AllianceError("bad_state")
    tag = str(mo.get(actor) or "").strip()
    if not tag:
        raise AllianceError("not_in_alliance")
    # actor role gate
    a = (doc.get("alliances") or {}).get(tag) if isinstance(doc.get("alliances"), dict) else None
    if not isinstance(a, dict):
        raise AllianceError("alliance_not_found")
    roles = a.get("roles") if isinstance(a.get("roles"), dict) else {}
    actor_role = str((roles or {}).get(actor) or "member")
    cfg = _load_alliance_cfg(workdir)
    allowed = cfg.get("invite_roles") if isinstance(cfg.get("invite_roles"), list) else ["leader", "officer"]
    if actor_role not in [str(x) for x in allowed]:
        raise AllianceError("forbidden")
    invites = a.get("invites") if isinstance(a.get("invites"), dict) else {}
    if not isinstance(invites, dict):
        invites = {}
    # cleanup expired invites deterministically
    tick = _get_tick(workdir)
    for k in sorted(list(invites.keys())):
        inv = invites.get(k)
        if not isinstance(inv, dict):
            continue
        exp = _int0(inv.get("expires_tick"))
        if exp > 0 and int(tick) > int(exp):
            del invites[k]
    # cap pending invites
    try:
        max_pending = int(cfg.get("max_pending_invites") or 50)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        max_pending = 50
    if max_pending > 0 and len(invites) >= max_pending and str(target) not in invites:
        raise AllianceError("invite_limit")
    try:
        ttl = int(cfg.get("invite_ttl_ticks") or 600)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        ttl = 600
    if ttl <= 0:
        ttl = 600
    invites[target] = {"invited_by": actor, "tick": int(tick), "expires_tick": int(tick) + int(ttl)}
    a["invites"] = invites
    # persist
    alliances = doc.get("alliances") if isinstance(doc.get("alliances"), dict) else {}
    alliances[tag] = a
    doc["alliances"] = alliances
    save_alliances(workdir, doc)
    from game.mvp.event_types import ALLIANCE_INVITED
    append_event(workdir, event_type=ALLIANCE_INVITED, tick=tick, player_id=actor, payload={"tag": tag, "target_player_id": target}, targets=[target])
    return {"ok": True, "tag": tag, "target_player_id": target}


def accept_invite(workdir: str, *, player_id: str, tag: Any, client_request_id: Optional[str] = None) -> Dict[str, Any]:
    """Accept an invite into an alliance.

    This is join_alliance with an explicit invite requirement check.
    """
    pid = str(player_id or "").strip()
    if not pid:
        raise AllianceError("missing_player_id")
    t = _norm_tag(tag)
    _validate_tag(t)
    doc = load_alliances(workdir)
    alliances = doc.get("alliances") if isinstance(doc, dict) else {}
    if not isinstance(alliances, dict):
        raise AllianceError("bad_state")
    a = alliances.get(t)
    if not isinstance(a, dict):
        raise AllianceError("alliance_not_found")
    invites = a.get("invites") if isinstance(a.get("invites"), dict) else {}
    if not isinstance(invites, dict) or pid not in invites:
        raise AllianceError("invite_missing")
    # Delegate to join (which will also consume invite when configured)
    return join_alliance(workdir, player_id=pid, tag=t, client_request_id=client_request_id)


def revoke_invite(workdir: str, *, actor_id: str, target_player_id: str) -> Dict[str, Any]:
    """Revoke a pending invite from your alliance (role-gated)."""
    actor = str(actor_id or "").strip()
    target = str(target_player_id or "").strip()
    if not actor or not target:
        raise AllianceError("missing_player_id")
    doc = load_alliances(workdir)
    mo = doc.get("member_of") if isinstance(doc, dict) else {}
    if not isinstance(mo, dict):
        raise AllianceError("bad_state")
    tag = str(mo.get(actor) or "").strip()
    if not tag:
        raise AllianceError("not_in_alliance")
    alliances = doc.get("alliances") if isinstance(doc, dict) else {}
    if not isinstance(alliances, dict):
        raise AllianceError("bad_state")
    a = alliances.get(tag)
    if not isinstance(a, dict):
        raise AllianceError("alliance_not_found")
    roles = a.get("roles") if isinstance(a.get("roles"), dict) else {}
    actor_role = str((roles or {}).get(actor) or "member")
    cfg = _load_alliance_cfg(workdir)
    allowed = cfg.get("invite_roles") if isinstance(cfg.get("invite_roles"), list) else ["leader", "officer"]
    if actor_role not in [str(x) for x in allowed]:
        raise AllianceError("forbidden")
    invites = a.get("invites") if isinstance(a.get("invites"), dict) else {}
    if not isinstance(invites, dict) or str(target) not in invites:
        return {"ok": True, "tag": tag, "target_player_id": target, "already": True}
    try:
        del invites[str(target)]
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        raise AssertionError("ALLIANCE_INVITE_DELETE_FAILED") from e
    a["invites"] = invites
    alliances[tag] = a
    doc["alliances"] = alliances
    save_alliances(workdir, doc)
    tick = _get_tick(workdir)
    try:
        from game.mvp.event_types import ALLIANCE_INVITE_REVOKED
        append_event(workdir, event_type=ALLIANCE_INVITE_REVOKED, tick=int(tick), player_id=actor, payload={"tag": tag, "target_player_id": target}, targets=[target])
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        raise AssertionError("ALLIANCE_INVITE_REVOKED_EVENT_FAILED") from e
    return {"ok": True, "tag": tag, "target_player_id": target}


def cleanup_expired_invites(workdir: str) -> Dict[str, Any]:
    """Remove expired invites deterministically and emit audit events.

    Called from tick_runner so expiry is enforced as a SSOT world rule.
    """
    doc = load_alliances(workdir)
    alliances = doc.get("alliances") if isinstance(doc, dict) else None
    if not isinstance(alliances, dict):
        raise AssertionError("ALLIANCES_JSON_MISSING_ALLIANCES")
    tick = _get_tick(workdir)
    expired: List[Dict[str, Any]] = []
    for tag in sorted(alliances.keys()):
        a = alliances.get(tag)
        if not isinstance(a, dict):
            continue
        invites = a.get("invites") if isinstance(a.get("invites"), dict) else {}
        if not isinstance(invites, dict) or not invites:
            continue
        for pid in sorted(list(invites.keys())):
            inv = invites.get(pid)
            if not isinstance(inv, dict):
                continue
            exp = _int0(inv.get("expires_tick"))
            if exp > 0 and int(tick) > int(exp):
                del invites[pid]
                expired.append({"tag": str(tag), "player_id": str(pid), "expires_tick": int(exp)})
        a["invites"] = invites
        alliances[tag] = a
    if expired:
        doc["alliances"] = alliances
        save_alliances(workdir, doc)
        from game.mvp.event_types import ALLIANCE_INVITE_EXPIRED
        for e in expired:
            append_event(workdir, event_type=ALLIANCE_INVITE_EXPIRED, tick=int(tick), player_id=str(e["player_id"]), payload={"tag": str(e["tag"]), "expires_tick": int(e["expires_tick"])}, targets=[])
    return {"ok": True, "expired": expired}
