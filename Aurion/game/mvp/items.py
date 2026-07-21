from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any, Dict, Mapping, Optional


ITEMS_SCHEMA = "items_v1"
ITEMS_SCHEMA_VERSION = 1

# items.json is a shared side-file that MANY code paths read-modify-write in the
# same process — the world ticker thread, per-request HTTP handler threads
# (beta/start REGISTER, dungeon/expedition reward mints, key spends, equips).
# The write was a plain (non-atomic) write_text and each mutator did an
# independent read -> modify -> write with no serialization, so two overlapping
# writers lost-updated each other: the second writer's stale base clobbered the
# first, and a reader catching a half-written file fell back to the empty
# default and then PERSISTED it — wiping every player's blueprints, unitgear and
# keys. On a busy multi-guest world items.json degraded to {"players": {}},
# which locked the Forge (no unlocked recipes) and stranded the whole
# blueprint -> recipe -> kit -> equipped-squad chain. Reentrant so a mutator may
# call ensure_items_doc() while already holding it.
_ITEMS_LOCK = threading.RLock()


def _append_keys_audit(workdir: str, *, rec: Dict[str, Any], keep_last: int = 4000) -> None:
    """OPS-only audit for dungeon keys (mint/spend/trade).

    This is non-truth and bounded. It is used for season metrics.
    """

    from aurion_core.canonical_json import canonical_dumps

    ops = Path(workdir) / "ops"
    ops.mkdir(parents=True, exist_ok=True)
    p = ops / "keys_audit.jsonl"
    with p.open("a", encoding="utf-8") as f:
        f.write(canonical_dumps(rec) + "\n")

    try:
        lines = p.read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError, TypeError, UnicodeDecodeError):
        return
    if len(lines) <= int(keep_last):
        return
    tail = "\n".join(lines[-int(keep_last):]) + "\n"
    p.write_text(tail, encoding="utf-8")


def _read_json(path: Path, default: Dict[str, Any]) -> Dict[str, Any]:
    if not path.exists():
        return dict(default)
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
        return dict(default)


def _write_json(path: Path, obj: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    obj.setdefault("schema", ITEMS_SCHEMA)
    obj.setdefault("schema_version", ITEMS_SCHEMA_VERSION)
    from aurion_core.canonical_json import canonical_dumps

    # Atomic write: a reader must never observe a half-written items.json (which
    # would parse-fail and fall back to the empty default). Write a temp file on
    # the same directory, then os.replace() it into place — replace is atomic on
    # the filesystem, so every read sees either the whole old doc or the whole
    # new one.
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(canonical_dumps(obj) + "\n", encoding="utf-8")
    os.replace(str(tmp), str(path))


def _items_path(workdir: str) -> Path:
    return Path(workdir) / "items.json"


def ensure_items_doc(workdir: str) -> Dict[str, Any]:
    """Ensure items.json exists and has the required shape."""
    with _ITEMS_LOCK:
        p = _items_path(workdir)
        existed = p.exists()
        doc = _read_json(p, {"schema": ITEMS_SCHEMA, "schema_version": ITEMS_SCHEMA_VERSION, "players": {}})
        changed = False

        # Backward-compat migration:
        # Legacy tests and older builds may write:
        #   {"schema":"items_v1","items": {"p1": {"voucher/x": 11}}}
        # New SSOT shape is:
        #   {"schema":"items_v1","players": {"p1": {"fungible": {"voucher/x": 11}}}}
        if isinstance(doc, dict) and "players" not in doc and isinstance(doc.get("items"), dict):
            legacy = doc.get("items")
            players2: Dict[str, Any] = {}
            for pid, inv in sorted(legacy.items(), key=lambda it: str(it[0])):
                if not isinstance(inv, dict):
                    continue
                fung: Dict[str, int] = {}
                for item_id, qty in sorted(inv.items(), key=lambda it: str(it[0])):
                    try:
                        q = int(qty or 0)
                    except (ValueError, TypeError):
                        q = 0
                    if q > 0:
                        fung[str(item_id)] = q
                players2[str(pid)] = {"fungible": fung}
            doc.pop("items", None)
            doc["players"] = players2
            changed = True
        players = doc.get("players")
        if not isinstance(players, dict):
            players = {}
            doc["players"] = players
            changed = True
        # A pure read must NOT rewrite items.json — the old unconditional write
        # made every reader a writer, multiplying the concurrent-write surface
        # that lost-updated inventories. Persist only when we created or migrated.
        if changed or not existed:
            _write_json(p, doc)
        return doc


def _ensure_player(doc: Dict[str, Any], player_id: str) -> Dict[str, Any]:
    players = doc.get("players")
    if not isinstance(players, dict):
        players = {}
        doc["players"] = players
    st = players.get(player_id)
    if not isinstance(st, dict):
        st = {"fungible": {}}
        players[player_id] = st
    fung = st.get("fungible")
    if not isinstance(fung, dict):
        fung = {}
        st["fungible"] = fung

    # Permanent blueprint unlocks (per-player). Stored as dict for canonical ordering.
    # Shape: {"bp/unit_spear_t1": 1, ...}
    bps = st.get("unlocked_blueprints")
    if not isinstance(bps, dict):
        bps = {}
        st["unlocked_blueprints"] = bps
    return st


def is_blueprint_unlocked(*, workdir: str, player_id: str, blueprint_id: str) -> bool:
    doc = ensure_items_doc(workdir)
    st = _ensure_player(doc, str(player_id))
    bps = st.get("unlocked_blueprints")
    if not isinstance(bps, dict):
        return False
    return int(bps.get(str(blueprint_id)) or 0) > 0


def unlock_blueprint(*, workdir: str, player_id: str, blueprint_id: str) -> None:
    """Mark blueprint as permanently unlocked for the player. Deterministic write."""
    with _ITEMS_LOCK:
        doc = ensure_items_doc(workdir)
        st = _ensure_player(doc, str(player_id))
        bps = st.get("unlocked_blueprints")
        if not isinstance(bps, dict):
            bps = {}
            st["unlocked_blueprints"] = bps
        bps[str(blueprint_id)] = 1
        p = Path(str(workdir)) / "items.json"
        _write_json(p, doc)


def add_items(*, workdir: str, player_id: str, items: Mapping[str, int]) -> Dict[str, Any]:
    """Add fungible items to a player's inventory.

    Items keys are strings like:
      - book/basic
      - key/dungeon_t1
      - bp/weapon_spear_t1
      - token/research_progress_v1
    """
    if not items:
        return {"ok": True, "added": {}}

    # Registry enforcement: minted items must be registered templates.
    from game.mvp.item_registry import require_registered_item_id

    added: Dict[str, int] = {}
    with _ITEMS_LOCK:
        p = _items_path(workdir)
        doc = ensure_items_doc(workdir)
        st = _ensure_player(doc, str(player_id))
        fung = st["fungible"]

        for k in sorted(items.keys()):
            v = int(items.get(k, 0) or 0)
            if v <= 0:
                continue
            kk = str(k)
            require_registered_item_id(workdir=workdir, item_id=kk)
            fung[kk] = int(fung.get(kk, 0) or 0) + v
            added[kk] = int(added.get(kk, 0) or 0) + v

        _write_json(p, doc)
    return {"ok": True, "added": added}


def spend_items(*, workdir: str, player_id: str, items: Mapping[str, int], key_audit_type: Optional[str] = "KEY_SPENT", key_audit_meta: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Spend fungible items. Fail-closed on insufficient balance."""
    # Registry enforcement: only registered item_ids may be consumed.
    from game.mvp.item_registry import require_registered_item_id
    need: Dict[str, int] = {}
    with _ITEMS_LOCK:
        p = _items_path(workdir)
        doc = ensure_items_doc(workdir)
        st = _ensure_player(doc, str(player_id))
        fung = st["fungible"]

        for k in sorted(items.keys()):
            v = int(items.get(k, 0) or 0)
            if v > 0:
                kk = str(k)
                require_registered_item_id(workdir=workdir, item_id=kk)
                need[kk] = v

        for k, v in need.items():
            have = int(fung.get(k, 0) or 0)
            if have < v:
                return {"ok": False, "code": "insufficient_item", "detail": {"item": k, "have": have, "need": v}}

        for k, v in need.items():
            fung[k] = int(fung.get(k, 0) or 0) - v
            if int(fung[k]) <= 0:
                fung.pop(k, None)

        _write_json(p, doc)

    key_spent: Dict[str, int] = {}
    for iid, qty in sorted(need.items()):
        if str(iid).startswith("key/dungeon_t"):
            key_spent[str(iid)] = int(qty)
    if key_spent and key_audit_type is not None:
        world = _read_json(Path(workdir) / "world.json", {})
        tick = 0
        if isinstance(world, dict):
            try:
                tick = int(world.get("tick") or 0)
            except (ValueError, TypeError):
                tick = 0
        meta = dict(key_audit_meta or {})
        # Legacy audit (backward compatibility)
        _append_keys_audit(
            workdir,
            rec={
                "type": str(key_audit_type or "KEY_SPENT"),
                "tick": int(tick),
                "player_id": str(player_id),
                **meta,
                "items": dict(key_spent),
            },
        )
        # New unified audit (keys_audit_v1)
        try:
            from game.mvp.keys_audit_v1 import append_key_audit_event
            audit_kind = "trade" if str(key_audit_type) == "KEY_TRADED" else "spend"
            for iid, qty in sorted(key_spent.items(), key=lambda kv: str(kv[0])):
                append_key_audit_event(
                    workdir=str(workdir),
                    tick=int(tick),
                    kind=audit_kind,
                    player_id=str(player_id),
                    item_id=str(iid),
                    qty=int(qty),
                    meta=meta,
                )
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
            # Best-effort: audit write failure should not break spend
            _ = e  # Explicitly acknowledge exception
        # SSOT world.stats (in-season visibility): keys spent/traded totals.
        from game.mvp.metrics import bump_stats_int, bump_stats_map, key_tier_from_item_id, update_world_stats
        wpath = Path(workdir) / "world.json"
        try:
            wdoc = json.loads(wpath.read_text(encoding="utf-8")) if wpath.exists() else {"schema": "world_v0", "tick": int(tick), "stats": {}}
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            wdoc = {"schema": "world_v0", "tick": int(tick), "stats": {}}
        st = wdoc.get("stats") if isinstance(wdoc.get("stats"), dict) else {}
        if not isinstance(st, dict):
            st = {}
        for _iid, _q in sorted(key_spent.items()):
            tier = key_tier_from_item_id(str(_iid))
            if str(key_audit_type) == "KEY_TRADED":
                bump_stats_int(st, "keys_traded_total", int(_q))
                if tier:
                    bump_stats_map(st, "keys_traded_by_tier", str(tier), int(_q))
            else:
                bump_stats_int(st, "keys_spent_total", int(_q))
                if tier:
                    bump_stats_map(st, "keys_spent_by_tier", str(tier), int(_q))
        update_world_stats(workdir, tick=int(tick), updates=st)
    return {"ok": True, "spent": need}


def transfer_items(*, workdir: str, seller_id: str, buyer_id: str, items: Mapping[str, int]) -> Dict[str, Any]:
    """Atomic transfer of fungible items from seller -> buyer."""
    # Hold the items lock across the whole spend+add so no other writer can
    # interleave between the two legs (reentrant — spend_items/add_items
    # re-acquire it).
    with _ITEMS_LOCK:
        s = spend_items(workdir=workdir, player_id=str(seller_id), items=items, key_audit_type=None, key_audit_meta=None)
        if not s.get("ok"):
            return s
        a = add_items(workdir=workdir, player_id=str(buyer_id), items=items)
        if not a.get("ok"):
            # Extremely unlikely (write error). Fail-closed by refunding seller.
            add_items(workdir=workdir, player_id=str(seller_id), items=items)
            return {"ok": False, "code": "transfer_failed"}
    return {"ok": True, "transferred": dict(items)}
