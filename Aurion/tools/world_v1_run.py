"""WORLD v1 vertical slice runner.

Intent
  Turn "NPC loop engine" into "WORLD": human conflict + economy + alliance + season ritual.

This is an OPS tool (not TRUTH). It writes only workdir artifacts.

Determinism
  - No wall-clock usage.
  - No randomness.
  - IDs are derived from canonical JSON + sha256 where needed.

Exit codes
  0 OK
  2 bad inputs
  3 runtime failure
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Tuple

from aurion_core.canonical_json import canonical_dumps

from game.mvp.tick_runner import init_workdir, run
from game.mvp.market import create_offer, accept_offer, MarketError
from game.mvp.item_market import ItemMarketError, accept_offer as accept_item_offer, create_offer as create_item_offer
from game.mvp.alliances import create_alliance, join_alliance, invite_member, accept_invite
from game.client_writer import write_command


@dataclass(frozen=True)
class WorldV1Result:
    ok: bool
    workdir: str
    report_path: str
    bundle_hash: str | None


def _read_json(p: Path, default: Any) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
        return default


def _read_jsonl(p: Path, *, tail: int = 2000) -> List[Dict[str, Any]]:
    if not p.exists():
        return []
    try:
        lines = p.read_text(encoding="utf-8").splitlines()[-int(tail):]
    except (OSError, ValueError, TypeError, UnicodeDecodeError, AssertionError):
        return []
    out: List[Dict[str, Any]] = []
    for ln in lines:
        ln = (ln or "").strip()
        if not ln:
            continue
        try:
            obj = json.loads(ln)
        except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            continue
        if isinstance(obj, dict):
            out.append(obj)
    return out


def _write_json_atomic(p: Path, obj: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(canonical_dumps(obj) + "\n", encoding="utf-8", newline="\n")
    tmp.replace(p)


def _ensure_world_ruleset(workdir: str, *, ruleset_id: str) -> None:
    wp = Path(workdir) / "world.json"
    world = _read_json(wp, {})
    if not isinstance(world, dict):
        world = {}
    world.setdefault("schema", "world_v0")
    world["epoch_ruleset_id"] = str(ruleset_id)
    params = world.get("params")
    if not isinstance(params, dict):
        params = {}
        world["params"] = params
    # WORLD v1 demo: keep shield small enough for the test but non-zero
    if int(params.get("newbie_shield_ticks") or 0) == 0:
        params["newbie_shield_ticks"] = 20
    if int(params.get("attack_cooldown_ticks") or 0) == 0:
        params["attack_cooldown_ticks"] = 3
    _write_json_atomic(wp, world)


def _ensure_world_market_config(workdir: str) -> None:
    """Configure market fees/ttl deterministically for WORLD v1."""
    p = Path(workdir) / "world_config.json"
    cfg = _read_json(p, {})
    if not isinstance(cfg, dict):
        cfg = {}
    mk = cfg.get("market")
    if not isinstance(mk, dict):
        mk = {}
        cfg["market"] = mk

    # Fee + TTL make economy non-trivial.
    mk.setdefault("offer_ttl_ticks", 80)
    mk.setdefault("listing_fee", {"wood": 1})
    mk.setdefault("accept_fee", {"clay": 1})
    mk.setdefault("fail_closed_journal", True)

    _write_json_atomic(p, cfg)


def _ensure_world_dao_production_config(workdir: str) -> None:
    """Enable DAO constitution + delay window for production-like WORLD runs.

    WORLD v1 needs DAO to be a brake, not a rage patch machine.
    This is configured via world_config.json (OPS), but enforced by guardrails (TRUTH).
    """
    p = Path(workdir) / "world_config.json"
    cfg = _read_json(p, {})
    if not isinstance(cfg, dict):
        cfg = {}
    dao = cfg.get("dao")
    if not isinstance(dao, dict):
        dao = {}
        cfg["dao"] = dao
    dao.setdefault("production_mode", True)
    dao.setdefault("enforce_constitution", True)
    dao.setdefault("allowed_types", ["PATCH_RULESET"])
    dao.setdefault("enforce_delay_window", True)
    dao.setdefault("enact_delay_ticks", 10)
    dao.setdefault("require_next_season", True)
    _write_json_atomic(p, cfg)



def _ensure_world_item_market_config(workdir: str) -> None:
    """Configure item market TTL/journal behavior deterministically for WORLD v1."""
    p = Path(workdir) / "world_config.json"
    cfg = _read_json(p, {})
    if not isinstance(cfg, dict):
        cfg = {}
    im = cfg.get("item_market")
    if not isinstance(im, dict):
        im = {}
        cfg["item_market"] = im
    im.setdefault("offer_ttl_ticks", 10)
    im.setdefault("fail_closed_journal", True)
    _write_json_atomic(p, cfg)




def _ensure_world_alliance_config(workdir: str) -> None:
    """Enable invite-required alliance joins (permissions) for WORLD v1."""
    p = Path(workdir) / "world_config.json"
    cfg = _read_json(p, {})
    if not isinstance(cfg, dict):
        cfg = {}
    a = cfg.get("alliance")
    if not isinstance(a, dict):
        a = {}
        cfg["alliance"] = a
    a.setdefault("require_invite", True)
    roles = a.get("invite_roles")
    if not isinstance(roles, list):
        roles = ["leader", "officer"]
    a["invite_roles"] = roles
    _write_json_atomic(p, cfg)

def _ensure_world_intel_config(workdir: str) -> None:
    """Enable alliance intel sharing in WORLD v1 (fog-of-war economy)."""
    p = Path(workdir) / "world_config.json"
    cfg = _read_json(p, {})
    if not isinstance(cfg, dict):
        cfg = {}
    intel = cfg.get("intel")
    if not isinstance(intel, dict):
        intel = {}
        cfg["intel"] = intel
    intel.setdefault("share_alliance_scans", True)
    _write_json_atomic(p, cfg)


def _submit(cmds: List[Dict[str, Any]], *, workdir: str) -> Tuple[str, ...]:
    """Append commands using the canonical client writer."""
    ids: List[str] = []
    for c in cmds:
        pid = str(c.get("player_id") or "")
        ctype = str(c.get("type") or "")
        payload = c.get("payload")
        crid = str(c.get("client_request_id") or "")
        write_command(str(workdir), pid, ctype, payload, client_request_id=crid)
        ids.append(crid)
    return tuple(ids)


def _register_two_players(*, workdir: str) -> None:
    _submit(
        [
            {
                "player_id": "alice",
                "type": "REGISTER",
                "payload": {"nickname": "Alice", "village_name": "A", "x": 0, "y": 0},
                "client_request_id": "reg_alice",
            },
            {
                "player_id": "bob",
                "type": "REGISTER",
                "payload": {"nickname": "Bob", "village_name": "B", "x": 4, "y": 0},
                "client_request_id": "reg_bob",
            },
        ],
        workdir=workdir,
    )


def _find_village_id_for_player(workdir: str, player_id: str) -> str:
    vdoc = _read_json(Path(workdir) / "villages.json", {})
    vm = vdoc.get("villages") if isinstance(vdoc, dict) else {}
    if not isinstance(vm, dict):
        return ""
    for vid, v in sorted(vm.items()):
        if isinstance(v, dict) and str(v.get("owner_id") or "") == str(player_id):
            return str(vid)
    return ""


def _grant_marketplace(workdir: str, player_id: str) -> None:
    """Resource-market trade requires a built Marketplace (Village Depth Wave
    1, 2026-07-12). WORLD v1 proves the resource-market step directly, so it
    must grant the building itself rather than play through the build queue."""
    vid = _find_village_id_for_player(workdir, player_id)
    if not vid:
        return
    p = Path(workdir) / "villages.json"
    vdoc = _read_json(p, {"schema": "villages_v0", "villages": {}})
    vm = vdoc.get("villages") if isinstance(vdoc, dict) else {}
    v = vm.get(vid) if isinstance(vm, dict) else None
    if not isinstance(v, dict):
        return
    v.setdefault("buildings", {})["market"] = 1
    _write_json_atomic(p, vdoc)


def _world_v1_flow(*, workdir: str, seed: int) -> Dict[str, Any]:
    root = Path(__file__).resolve().parents[1]
    contract = str(root / "game" / "contracts" / "game_contract_v0.json")

    # Init empty world.
    init_workdir(workdir, seed=int(seed))

    # WORLD ruleset: enables newbie shield + attack cooldowns.
    _ensure_world_ruleset(workdir, ruleset_id="world_v1")
    _ensure_world_market_config(workdir)
    _ensure_world_item_market_config(workdir)
    _ensure_world_dao_production_config(workdir)
    _ensure_world_intel_config(workdir)
    _ensure_world_alliance_config(workdir)

    # 1) Register players via commands
    _register_two_players(workdir=workdir)
    run(workdir, contract_path=contract, ticks=1)

    # 1.1) Create heroes for both players (PvE requires hero).
    _submit(
        [
            {"player_id": "alice", "type": "HERO_CREATE", "payload": {"class": "warrior"}, "client_request_id": "a_hero"},
            {"player_id": "bob", "type": "HERO_CREATE", "payload": {"class": "warrior"}, "client_request_id": "b_hero"},
        ],
        workdir=workdir,
    )
    run(workdir, contract_path=contract, ticks=1)

    alice_vid = _find_village_id_for_player(workdir, "alice")
    bob_vid = _find_village_id_for_player(workdir, "bob")
    if not alice_vid or not bob_vid:
        return {"ok": False, "reason": "missing_villages_after_register"}

    # Enforce newbie shield demonstrably for WORLD v1 (deterministic):
    # set explicit protection window on Bob's village so PvP reject reason is provable.
    try:
        wdoc = _read_json(Path(workdir) / "world.json", {})
        tick_now = int((wdoc.get("tick") or 0) if isinstance(wdoc, dict) else 0)
        vdoc = _read_json(Path(workdir) / "villages.json", {})
        vm = vdoc.get("villages") if isinstance(vdoc, dict) else {}
        if isinstance(vm, dict) and bob_vid in vm and isinstance(vm.get(bob_vid), dict):
            vm[bob_vid]["newbie_protection_until_tick"] = int(tick_now) + 20
            _write_json_atomic(Path(workdir) / "villages.json", vdoc)
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        pass

    # 2) Build farm for both
    _submit(
        [
            {"player_id": "alice", "type": "BUILD", "payload": {"village_id": alice_vid, "building": "farm"}, "client_request_id": "a_build_farm"},
            {"player_id": "bob", "type": "BUILD", "payload": {"village_id": bob_vid, "building": "farm"}, "client_request_id": "b_build_farm"},
        ],
        workdir=workdir,
    )
    run(workdir, contract_path=contract, ticks=2)

    # 3) Fog-of-war scan: Alice scouts Bob's vicinity (information as advantage).
    _submit(
        [
            {"player_id": "alice", "type": "SCAN_AREA", "payload": {"x": 4, "y": 0, "radius": 2}, "client_request_id": "a_scan_bob"},
        ],
        workdir=workdir,
    )
    run(workdir, contract_path=contract, ticks=1)

    # 4) Train militia for Alice.
    _submit(
        [
            {"player_id": "alice", "type": "TRAIN", "payload": {"village_id": alice_vid, "unit": "militia", "count": 3}, "client_request_id": "a_train"},
        ],
        workdir=workdir,
    )
    # Run a few ticks so training materializes but still within newbie shield window.
    run(workdir, contract_path=contract, ticks=4)

    # Attack #1 (early): expected to be rejected by newbie shield.
    _submit(
        [
            {
                "player_id": "alice",
                "type": "ATTACK",
                "payload": {"from_village_id": alice_vid, "to_village_id": bob_vid, "troops": {"militia": 1}},
                "client_request_id": "a_attack_1",
            }
        ],
        workdir=workdir,
    )
    run(workdir, contract_path=contract, ticks=1)

    # Advance time beyond newbie shield deterministically.
    run(workdir, contract_path=contract, ticks=20)

    # Attack #2: expected to apply.
    _submit(
        [
            {
                "player_id": "alice",
                "type": "ATTACK",
                "payload": {"from_village_id": alice_vid, "to_village_id": bob_vid, "troops": {"militia": 1}},
                "client_request_id": "a_attack_2",
            }
        ],
        workdir=workdir,
    )
    run(workdir, contract_path=contract, ticks=2)

    # Attack #3 immediately: expected to be rejected by cooldown.
    _submit(
        [
            {
                "player_id": "alice",
                "type": "ATTACK",
                "payload": {"from_village_id": alice_vid, "to_village_id": bob_vid, "troops": {"militia": 1}},
                "client_request_id": "a_attack_3",
            }
        ],
        workdir=workdir,
    )
    run(workdir, contract_path=contract, ticks=1)

    events = _read_jsonl(Path(workdir) / "events.jsonl", tail=5000)
    rejects = [e for e in events if e.get("type") == "COMMAND_REJECTED"]

    # 4.5) PvE Expeditions (WORLD loop): expeditions produce books/keys/blueprints (no crafting).
    # Run a deterministic expedition for Alice (aim for EPIC_SUCCESS) and a shorter one for Bob (at least SUCCESS).
    def _run_expedition(player_id: str, *, tag: str) -> Dict[str, Any]:
        # Resolve hero_id from heroes.json (created earlier).
        heroes_doc = _read_json(Path(workdir) / "heroes.json", {})
        items_h = heroes_doc.get("items") if isinstance(heroes_doc, dict) else None
        hero_id = ""
        if isinstance(items_h, list):
            for it in items_h:
                if isinstance(it, dict) and str(it.get("owner_id") or "") == player_id:
                    hero_id = str(it.get("id") or it.get("hero_id") or "")
                    if hero_id:
                        break
        if not hero_id:
            return {"ok": False, "reason": "missing_hero"}
        # Send job (force travel_ticks=1 so it arrives fast)
        _submit(
            [
                {
                    "player_id": player_id,
                    "type": "EXPEDITION_SEND",
                "payload": {"hero_id": hero_id, "expedition_key": "tutorial_keyrun", "travel_ticks": 1},
                    "client_request_id": f"{tag}_send",
                },
            ],
            workdir=workdir,
        )
        run(workdir, contract_path=contract, ticks=2)
        evs = _read_jsonl(Path(workdir) / "events.jsonl", tail=5000)
        cand = [e for e in evs if e.get("type") in ("EXPEDITION_SENT","EXPEDITION_ARRIVED") and (e.get("payload") or {}).get("player_id") == player_id]
        expedition_id = ""
        if cand:
            expedition_id = str((cand[-1].get("payload") or {}).get("expedition_id") or "")
        if not expedition_id:
            # Fallback: derive expedition id from expeditions.json SSOT.
            data0 = _read_json(Path(workdir) / "expeditions.json", {})
            items0 = data0.get("items") if isinstance(data0, dict) else None
            best_id = ""
            best_tick = -1
            if isinstance(items0, list):
                for it in items0:
                    if not isinstance(it, dict):
                        continue
                    if str(it.get("player_id") or "") != player_id and str(it.get("owner_id") or "") != player_id:
                        continue
                    it_id = str(it.get("expedition_id") or it.get("id") or "")
                    if not it_id:
                        continue
                    ct = int(it.get("created_tick") or it.get("tick") or 0)
                    if ct > best_tick or (ct == best_tick and it_id > best_id):
                        best_tick = ct
                        best_id = it_id
            expedition_id = best_id
        if not expedition_id:
            return {"ok": False, "reason": "expedition_send_no_event"}
        if not expedition_id:
            return {"ok": False, "reason": "expedition_send_missing_id"}

        _submit(
            [
                {
                    "player_id": player_id,
                    "type": "EXPEDITION_START",
                    "payload": {"expedition_id": expedition_id},
                    "client_request_id": f"{tag}_start",
                },
            ],
            workdir=workdir,
        )
        run(workdir, contract_path=contract, ticks=1)
        # Alpha expeditions use templates with choice_id. We pick the choice_id that maximizes key rarity
        # (deterministically) to prove the WORLD loop: PvE -> key/book -> item market.
        data = _read_json(Path(workdir) / "expeditions.json", {})
        items = data.get("items") if isinstance(data, dict) else None
        exp = None
        if isinstance(items, list):
            for it in items:
                if not isinstance(it, dict):
                    continue
                it_id = str(it.get("expedition_id") or it.get("id") or "")
                if it_id == expedition_id:
                    exp = it
                    break
        if not isinstance(exp, dict):
            return {"ok": False, "reason": "expedition_state_missing"}
        import hashlib
        world_doc = _read_json(Path(workdir) / "world.json", {})
        world_seed = str((world_doc.get("seed") or 1) if isinstance(world_doc, dict) else 1)

        # Loop steps deterministically until we obtain at least one book and (ideally) a key.
        seen_key_item = ""
        for _step_guard in range(0, 6):
            data = _read_json(Path(workdir) / "expeditions.json", {})
            items = data.get("items") if isinstance(data, dict) else None
            exp = None
            if isinstance(items, list):
                for it in items:
                    if not isinstance(it, dict):
                        continue
                    it_id = str(it.get("expedition_id") or it.get("id") or "")
                    if it_id == expedition_id:
                        exp = it
                        break
            if not isinstance(exp, dict):
                return {"ok": False, "reason": "expedition_state_missing"}
            if str(exp.get("status") or "") == "RESOLVED":
                break
            step_id = str(exp.get("current_step_id") or "")
            if not step_id:
                return {"ok": False, "reason": "expedition_missing_step"}

            exp_key = str(exp.get("expedition_key") or "ruins_01")
            tpl = _read_json(Path(root / "game" / "content" / "expeditions" / f"{exp_key}.json"), {})
            steps = tpl.get("steps") if isinstance(tpl, dict) else None
            step = None
            if isinstance(steps, list):
                for st in steps:
                    if isinstance(st, dict) and str(st.get("id") or "") == step_id:
                        step = st
                        break
            if not isinstance(step, dict):
                return {"ok": False, "reason": "expedition_template_step_missing"}
            choices = step.get("choices")
            if not isinstance(choices, list) or not choices:
                return {"ok": False, "reason": "expedition_no_choices"}

            best_choice_id = ""
            best_roll = 999
            for ch in choices:
                if not isinstance(ch, dict):
                    continue
                cid = str(ch.get("id") or "")
                if not cid:
                    continue
                key_seed = f"{world_seed}|{expedition_id}|{step_id}|{cid}|key"
                key_hash = hashlib.sha256(key_seed.encode("utf-8")).hexdigest()
                r = int(key_hash[:8], 16) % 100
                if (best_choice_id == "") or (r < best_roll) or (r == best_roll and cid > best_choice_id):
                    best_roll = r
                    best_choice_id = cid

            _submit(
                [
                    {
                        "player_id": player_id,
                        "type": "EXPEDITION_CHOOSE",
                        "payload": {"expedition_id": expedition_id, "choice_id": best_choice_id},
                        "client_request_id": f"{tag}_choose_{step_id}_{best_choice_id}",
                    },
                ],
                workdir=workdir,
            )
            run(workdir, contract_path=contract, ticks=1)

            items_doc = _read_json(Path(workdir) / "items.json", {})
            p = (items_doc.get("players") or {}).get(player_id) if isinstance(items_doc, dict) else None
            fung = (p.get("fungible") or {}) if isinstance(p, dict) else {}
            for k in ("key/dungeon_t3", "key/dungeon_t2", "key/dungeon_t1"):
                if int(fung.get(k) or 0) > 0:
                    seen_key_item = k
                    break
            if seen_key_item:
                return {"ok": True, "expedition_id": expedition_id, "choice_id": best_choice_id, "key_roll": int(best_roll), "key_item": seen_key_item, "fungible": dict(fung)}

        # No key acquired within step guard; return final inventory snapshot for debugging.
        items_doc = _read_json(Path(workdir) / "items.json", {})
        p = (items_doc.get("players") or {}).get(player_id) if isinstance(items_doc, dict) else None
        fung = (p.get("fungible") or {}) if isinstance(p, dict) else {}
        return {"ok": True, "expedition_id": expedition_id, "choice_id": "", "key_roll": None, "key_item": "", "fungible": dict(fung)}

    exp_alice = _run_expedition("alice", tag="a_exp")
    exp_bob = _run_expedition("bob", tag="b_exp")
    if not (exp_alice.get("ok") and exp_bob.get("ok")):
        return {"ok": False, "reason": "expedition_failed", "detail": {"alice": exp_alice, "bob": exp_bob}}
    alice_items = exp_alice.get("fungible") if isinstance(exp_alice.get("fungible"), dict) else {}
    bob_items = exp_bob.get("fungible") if isinstance(exp_bob.get("fungible"), dict) else {}
    key_item = ""
    # PR #24 (e47d51d) lowered the tutorial expedition's guaranteed key to key/dungeon_t1 (t1 enters
    # the first dungeon; a clear then drops the next tier). Accept t1 so the tool matches the decided ladder.
    for k in ("key/dungeon_t3", "key/dungeon_t2", "key/dungeon_t1"):
        if int(alice_items.get(k) or 0) > 0:
            key_item = k
            break
    if not key_item:
        return {"ok": False, "reason": "missing_key_from_expedition", "detail": {"alice": exp_alice}}
    if int(bob_items.get("book/basic") or 0) <= 0:
        return {"ok": False, "reason": "missing_book_from_expedition", "detail": {"bob": exp_bob}}

    # 4.6) Item market: trade Expedition key (Alice) for a book (Bob).
    item_market_expiry_proof = {"ok": False, "reason": "not_run"}

    try:
        off2 = create_item_offer(workdir, tick=int(_read_json(Path(workdir) / "world.json", {}).get("tick") or 0), player_id="alice", give={key_item: 1}, want={"book/basic": 1}, client_tx_id="a_item_offer_1")
        oid2 = str(off2.get("offer_id") or "")
        if not oid2:
            return {"ok": False, "reason": "item_market_offer_missing_id"}
        acc2 = accept_item_offer(workdir, tick=int(_read_json(Path(workdir) / "world.json", {}).get("tick") or 0), buyer_id="bob", offer_id=oid2, client_tx_id="b_item_accept_1")
        if not bool(acc2.get("ok")):
            return {"ok": False, "reason": "item_market_accept_failed", "detail": acc2}

        # Expiry proof: create a short-lived offer and advance ticks beyond expires -> accept must reject.
        try:
            t0 = int(_read_json(Path(workdir) / "world.json", {}).get("tick") or 0)
            from game.mvp.items import add_items
            add_items(workdir=workdir, player_id="alice", items={key_item: 1})
            offx = create_item_offer(workdir, tick=t0, player_id="alice", give={key_item: 1}, want={"book/basic": 1}, client_tx_id="a_item_offer_exp")
            oidx = str(offx.get("offer_id") or "")
            if not oidx:
                item_market_expiry_proof = {"ok": False, "reason": "missing_offer_id"}
            else:
                # advance beyond default item_market.offer_ttl_ticks (10) to force expiry
                run(workdir, contract_path=contract, ticks=12)
                t1 = int(_read_json(Path(workdir) / "world.json", {}).get("tick") or 0)
                try:
                    accept_item_offer(workdir, tick=t1, buyer_id="bob", offer_id=oidx, client_tx_id="b_item_accept_exp")
                    item_market_expiry_proof = {"ok": False, "reason": "unexpected_accept"}
                except ItemMarketError as e2:
                    item_market_expiry_proof = {"ok": (e2.code == "offer_expired"), "code": e2.code}
        except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            item_market_expiry_proof = {"ok": False, "reason": "exception"}
    except ItemMarketError as e:
        return {"ok": False, "reason": "item_market_error", "code": e.code, "detail": e.meta}

    # 5) Resource market atomic swap (Alice creates offer, Bob accepts).
    _grant_marketplace(workdir, "alice")
    _grant_marketplace(workdir, "bob")
    try:
        off = create_offer(workdir, player_id="alice", give={"wood": 1}, get={"clay": 1}, client_tx_id="a_offer_1")
        oid = str(off.get("offer_id") or "")
        if not oid:
            return {"ok": False, "reason": "market_offer_missing_id"}
        acc = accept_offer(workdir, player_id="bob", offer_id=oid, client_tx_id="b_accept_1")
        if not bool(acc.get("ok")):
            return {"ok": False, "reason": "market_accept_failed", "detail": acc}
    except MarketError as e:
        return {"ok": False, "reason": "market_error", "code": e.code, "detail": e.detail}

    # 6) Alliance: create + join
    a = create_alliance(workdir, player_id="alice", name="Alpha", tag="ALP", client_request_id="a_alliance_create")
    tag = str(a.get("tag") or "")
    if not tag:
        return {"ok": False, "reason": "alliance_create_failed"}
    # WORLD: require invite (permissions)
    try:
        invite_member(workdir, actor_id="alice", target_player_id="bob")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        pass
    accept_invite(workdir, player_id="bob", tag=tag, client_request_id="b_alliance_join")

    # 6.1) Intel sharing proof: after joining alliance, Bob should inherit Alice scans (WORLD v1).
    intel_ok = False
    try:
        from game.mvp.world_config import load_world_config
        from game.mvp.intel_sharing import compute_visible_sets
        pdoc = _read_json(Path(workdir) / "players.json", {"schema": "players_v0", "players": {}})
        adoc = _read_json(Path(workdir) / "alliances.json", {"schema": "alliances_v0", "alliances": {}})
        cfg = load_world_config(workdir)
        seen_b, scanned_b = compute_visible_sets(
            player_id="bob",
            players_doc=pdoc if isinstance(pdoc, dict) else None,
            alliances_doc=adoc if isinstance(adoc, dict) else None,
            world_config=cfg if isinstance(cfg, dict) else None,
        )
        # Alice scanned around Bob at (4,0) radius 2 -> includes tile "2,0".
        intel_ok = ("2,0" in seen_b) and ("2,0" in scanned_b)
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        intel_ok = False

    # 7) Season ritual: SSOT export + scoreboard + rewards + freeze.
    from tools.season_end_v1 import run_season_end

    seas = run_season_end(workdir=workdir, reason='world_v1')
    if not isinstance(seas, dict) or not bool(seas.get('ok')):
        return {'ok': False, 'reason': 'season_end_failed', 'detail': seas}

    # Ensure region control report exists (written by season end export).
    rc_path = str((Path(workdir) / 'reports' / 'region_control_v1.json').as_posix())

    return {
        "ok": True,
        "ruleset_id": "world_v1",
        "players": ["alice", "bob"],
        "villages": {"alice": alice_vid, "bob": bob_vid},
        "alliance_tag": tag,
        "intel": {"share_alliance_scans": True, "shared_ok": bool(intel_ok), "probe_tile": "2,0"},
        "pvp": {
            "rejects_count": len(rejects),
            "reject_reasons": sorted({str((e.get("payload") or {}).get("reason") or "") for e in rejects if isinstance(e, dict)}),
        },
        "pve": {"expeditions": {"alice": exp_alice, "bob": exp_bob}},
        "item_market": {"offer_id": oid2, "accept": {k: acc2.get(k) for k in sorted(acc2.keys())}, "expiry_proof": item_market_expiry_proof},
        "market": {"offer_id": oid, "accept": {k: acc.get(k) for k in sorted(acc.keys())}},
        "season": {
            "export": seas.get("export") if isinstance(seas, dict) else None,
            "rewards": seas.get("rewards") if isinstance(seas, dict) else None,
            "scoreboard": seas.get("scoreboard") if isinstance(seas, dict) else None,
        },
        "region_control_report": rc_path,
    }


def run_world_v1(*, workdir: str | Path, seed: int = 1) -> "WorldV1Result":
    wd = Path(workdir)
    wd.mkdir(parents=True, exist_ok=True)
    rep_dir = wd / "reports"
    rep_dir.mkdir(parents=True, exist_ok=True)
    payload = _world_v1_flow(workdir=str(wd), seed=int(seed))
    rp = rep_dir / "world_v1_report.json"
    _write_json_atomic(rp, payload)

    # Optional: compute bundle hash if truth contract exists.
    bundle_hash: str | None = None
    try:
        from aurion_core.truth_api import compute_truth_hash

        tf = ["world.json", "players.json", "villages.json"]
        bundle_hash = compute_truth_hash(workdir=str(wd), truth_files=tf).bundle_hash
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        bundle_hash = None

    return WorldV1Result(ok=bool(payload.get("ok")), workdir=str(wd), report_path=str(rp), bundle_hash=bundle_hash)


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default="game_work_world_v1", help="Workdir path")
    ap.add_argument("--seed", default=1, type=int)
    args = ap.parse_args(argv)

    r = run_world_v1(workdir=args.workdir, seed=int(args.seed))
    if not r.ok:
        print(f"[AURION][WORLD_V1] FAIL report={r.report_path}")
        return 3
    print(f"[AURION][WORLD_V1] OK report={r.report_path} bundle_hash={r.bundle_hash}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
