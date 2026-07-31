"""Unified player flow (the "one player state" — so the frontend is not a detective).

Pure re-shaping of the already-computed status envelope into a single, decision-oriented view:
the player's PHASE, the CURRENT GOAL (with a reason), the contextual AVAILABLE ACTIONS (each with the
exact api + payload to call), the LATEST RESULTS (truthful completion feed), and WARNINGS (economy
bottlenecks + the last rejection). The client renders this directly instead of stitching together
status + quests + map + reports + onboarding.

build_player_flow(status, player_id) -> dict  (schema "player_flow_v1")
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from game.mvp.quests_v1 import building_level


def _militia(status: Dict[str, Any]) -> int:
    t = status.get("troops") if isinstance(status.get("troops"), dict) else {}
    try:
        return int(t.get("militia") or 0)
    except (TypeError, ValueError):
        return 0


def _quest_guidance(cta: str, label: str) -> Dict[str, Any] | None:
    """Map a quest CTA that lives on another screen into an informational "go here" hint.

    These objectives (market, dungeon, alliance, season meta) are not one-click flow actions yet, so
    the hint is a DISABLED guidance card — the drivable build/train actions stay enabled, so the player
    is never left without a next move. Wiring these into real one-click actions is the next stage.
    """
    cta = str(cta or "")
    if cta.startswith("dungeon:"):
        return {"id": "guide_dungeon", "label": "🏰 Open Dungeon and start a run", "api": None,
                "query": {}, "payload": {}, "enabled": False, "reason": "Next system: Dungeon"}
    if "market" in cta:
        return {"id": "guide_market", "label": "🛒 Open Market and create/accept an offer", "api": None,
                "query": {}, "payload": {}, "enabled": False, "reason": "Next system: Market"}
    if cta.startswith("craft:"):
        return {"id": "guide_craft", "label": "⚒️ Open Crafting — turn shards into gear", "api": None,
                "query": {}, "payload": {}, "enabled": False, "reason": "Next system: Crafting"}
    if cta.startswith("map:attack"):
        return {"id": "guide_attack", "label": "⚔️ Open Map and raid an NPC camp", "api": None,
                "query": {}, "payload": {}, "enabled": False, "reason": "Next step in the quest chain"}
    # CONTRACT std. "no dead CTA / no silent fail" (2026-07-18): every quest CTA in the live
    # chain must yield a guidance card. tab:army / tab:village were uncovered, so when the
    # objective had no drivable action (e.g. t2_arm_villager needs equipped gear but the
    # inventory is empty) the flow showed only "build farm" and the real objective became
    # invisible — the rail asked for one thing while the board pointed somewhere else.
    _tab = {"tab:season_meta": ("📈 Open Season and complete the next quest", "season_meta"),
            "tab:more": ("⋯ Open More — unlock the next system", "more"),
            "tab:inventory": ("🎒 Open Inventory (hero/shards)", "inventory"),
            "tab:quests": ("📜 Open Quests", "quests"),
            "tab:army": ("🛡️ Open Army — equip your commander", "army"),
            "tab:village": ("🏘️ Open Village — build the next step", "village"),
            "tab:map": ("🗺️ Open Map", "map")}.get(cta)
    if _tab:
        return {"id": f"guide_{_tab[1]}", "label": _tab[0], "api": None, "query": {}, "payload": {},
                "enabled": False, "reason": "Next step in the quest chain"}
    return None


# Minimum army we consider "ready" for a first NPC raid (VS1 uses 3).
_RAID_READY_MILITIA = 5
_VS1_RAID_READY_MILITIA = 3
# B2 (playtest 2026-07-24): the guided first-raid "recommended" force is 1.5x the tutorial camp's LIVE
# garrison, and that camp is drip-reinforced over world-time, so on an aged world "recommended" climbs
# out of reach and the guided CTA trains militia forever (never advancing past t2_npc_win). Cap the
# guided first-raid recommendation to a fixed, reachable force (the seeded weak camp's ~1.5x4) so the
# rail reaches the raid CTA. Scoped to the tutorial's first raid only (the drip cap keeps the camp
# genuinely beatable at this size). OWNER: tutorial-feel constant — flag for playtest.
_GUIDED_FIRST_RAID_RECOMMENDED_CAP = 6
# B3 (playtest 2026-07-24): the first t1 dungeon is calibrated for a GEARED corridor party — "3 militia +
# 5 spear_t1" that levels the hero within the run (verified: it clears; a bare party wipes). The spear
# gear is CRAFTED from the onboarding blueprint (bp/unit_spear_t1), but the rail never guided craft+equip,
# so the guided player arrived bare and wiped. The arm-villager step now forges + equips up to this many
# spear_t1 before the dungeon. OWNER: tutorial-feel constant — flag for playtest.
# Held at 5 to fit the L1 hero squad_cap (DEFAULT_SQUAD_CAP=8 in
# dungeon_hero_model_v1.py). Fight stack = base militia + equipped spear
# (squad_combat_v1.normalize_stack adds, does not consume militia), so
# {militia:3, gear:5} normalises to {militia:3, spear_t1:5} = 8 fight units,
# exactly at the L1 cap. Bumping this without bumping the cap is a self-
# rejecting rail — squad_too_large before the first swing. Phase 2 v4's
# spear stat retune (2200/2800 -> 1200/1800) shrinks the party's power, not
# its headcount; the T1 clear test measures whether 8 total attackers still
# suffice with role-first stats.
_ARM_SQUAD_SPEAR_TARGET = 5


def _raid_ready_militia(status: Dict[str, Any]) -> int:
    vs = status.get("vertical_slice") if isinstance(status.get("vertical_slice"), dict) else {}
    if vs.get("enabled"):
        return _VS1_RAID_READY_MILITIA
    return _RAID_READY_MILITIA
# Build at least one core economy building (a producer/storage) before prioritizing the army; further
# builds are then driven by REAL bottlenecks (economy_pressure), not a forced sequence. First-hour pacing.
_ECONOMY_FIRST_BUILDINGS = 1


def _quick_build_id(building: str) -> str:
    """Village ring slots use crop_field; quest copy says farm."""
    b = str(building or "").strip()
    return "crop_field" if b == "farm" else b


# Phases where a claimable reward stays a SECONDARY action, never the primary gold button: economy
# bootstrap AND every guided climax step (arm → expedition → dungeon). #5/B8 — a stale first-quest
# reward must not hijack current_goal/primary away from the step the rail is driving.
_CLAIM_STAYS_SECONDARY_PHASES = frozenset({
    "spawn", "building_economy", "arming", "crafting", "expedition", "dungeon",
})


def _cap_actions_preserve_claim(actions: List[Dict[str, Any]], *, phase: str, max_n: int = 4) -> List[Dict[str, Any]]:
    """Cap actions but never drop claim_reward — it must stay visible in the flow board."""
    claim = next((a for a in actions if a.get("id") == "claim_reward"), None)
    rest = [a for a in actions if a.get("id") != "claim_reward"]
    if not claim:
        return rest[:max_n]
    kept = rest[: max_n - 1]
    slot = min(1 if phase in _CLAIM_STAYS_SECONDARY_PHASES else 0, len(kept))
    return kept[:slot] + [claim] + kept[slot:]


def _near_future_unlocks(
    *,
    phase: str,
    feed: List[Dict[str, Any]],
    mil: int,
    first_combat_done: bool,
    raid_ready: int = _RAID_READY_MILITIA,
) -> List[Dict[str, str]]:
    """Tease upcoming fun loops after scout/raid without changing mechanics."""
    unlocks: List[Dict[str, str]] = []
    kinds = {str(it.get("kind") or "") for it in feed if isinstance(it, dict)}
    if "SCOUT_RESULT" in kinds or phase in ("ready_to_raid", "training_army"):
        unlocks.append({"id": "dungeon_rumor", "label": "🏚️ Ruins nearby",
                        "hint": "After your first victory you unlock dungeon runs."})
    if first_combat_done or "RAID_RESULT" in kinds:
        unlocks.extend([
            {"id": "loot_chain", "label": "🎒 Loot chain",
             "hint": "Raid → shard → salvage → craft → stronger commander."},
            {"id": "hero_loop", "label": "🦸 Commander XP",
             "hint": "First win grants XP — wake your commander in Army."},
        ])
    if mil >= raid_ready and not first_combat_done:
        unlocks.append({"id": "first_blood", "label": "🩸 First blood",
                        "hint": "First NPC win = bonus loot + hero XP."})
    return unlocks[:4]


_EXPEDITION_CONTENT_DIR = Path(__file__).resolve().parents[2] / "game" / "content" / "expeditions"
_GUIDED_EXPEDITION_CACHE: Dict[str, Any] = {}


def _guided_expedition_key() -> Optional[str]:
    """The expedition the tutorial sends you on, as DECLARED by the catalog.

    index.json marks it `difficulty: 0` and tags it "tutorial" — resolve on that,
    never on the key's name, so renaming or replacing the tutorial route stays a
    content edit. Ties break on key order for determinism. Returns None if the
    catalog declares no tutorial route or its template is missing from disk — the
    caller then offers no action rather than a broken one.
    """
    if "key" not in _GUIDED_EXPEDITION_CACHE:
        key: Optional[str] = None
        try:
            idx = json.loads((_EXPEDITION_CONTENT_DIR / "index.json").read_text(encoding="utf-8"))
            cands = []
            for it in ((idx or {}).get("items") or []):
                if not isinstance(it, dict):
                    continue
                k = str(it.get("key") or "").strip()
                tags = [str(t) for t in (it.get("tags") or [])]
                if not k or "tutorial" not in tags:
                    continue
                try:
                    diff = int(it.get("difficulty"))
                except (TypeError, ValueError) as e:
                    _ = e  # a malformed difficulty just means "not the guided route"
                    diff = -1
                if diff == 0 and (_EXPEDITION_CONTENT_DIR / f"{k}.json").is_file():
                    cands.append(k)
            key = sorted(cands)[0] if cands else None
        except (OSError, ValueError, TypeError) as e:
            _ = e  # missing/broken content must not take the whole flow down
        _GUIDED_EXPEDITION_CACHE["key"] = key
    return _GUIDED_EXPEDITION_CACHE["key"]


def _guided_expedition_first_choice(step_id: str) -> Optional[str]:
    """First choice of a step in the guided template, for the one-click rail."""
    key = _guided_expedition_key()
    if not key or not step_id:
        return None
    cache_key = f"steps:{key}"
    if cache_key not in _GUIDED_EXPEDITION_CACHE:
        steps: Dict[str, Any] = {}
        try:
            doc = json.loads((_EXPEDITION_CONTENT_DIR / f"{key}.json").read_text(encoding="utf-8"))
            for st in (doc.get("steps") or []):
                if isinstance(st, dict) and st.get("id"):
                    steps[str(st["id"])] = st
        except (OSError, ValueError, TypeError) as e:
            _ = e
        _GUIDED_EXPEDITION_CACHE[cache_key] = steps
    step = (_GUIDED_EXPEDITION_CACHE[cache_key] or {}).get(str(step_id))
    choices = (step or {}).get("choices") or []
    first = choices[0] if choices and isinstance(choices[0], dict) else None
    cid = str((first or {}).get("id") or "").strip()
    return cid or None


def _guided_expedition_action(s: Dict[str, Any], *, player_id: str) -> Optional[Dict[str, Any]]:
    """One click for whatever the guided first expedition needs next.

    The Expedition Hall keeps its full route selection — this drives ONLY the
    tutorial's own run, and only while that quest is active. States, in order:
    no commander -> awaken; nothing sent -> send; arrived -> start; at a node ->
    take the first choice; travelling -> nothing (the player waits a tick).
    """
    hero = s.get("hero") if isinstance(s.get("hero"), dict) else {}
    surface = s.get("active_expeditions") if isinstance(s.get("active_expeditions"), dict) else {}
    items = [e for e in (surface.get("items") or []) if isinstance(e, dict)]
    live = next((e for e in items
                 if str(e.get("status") or "") in ("SENT", "TRAVELING", "ARRIVED", "IN_PROGRESS")), None)

    if live:
        eid = str(live.get("expedition_id") or "")
        phase = str(live.get("phase") or "")
        if not eid:
            return None
        if phase == "NODE":
            choice = _guided_expedition_first_choice(str(live.get("current_step_id") or ""))
            if not choice:
                return None
            return {
                "id": "expedition_choose",
                "label": "🗺️ Press on", "label_key": "flow.expedition_choose",
                "api": "/api/game/command", "query": {},
                "payload": {"type": "EXPEDITION_CHOOSE",
                            "payload": {"expedition_id": eid, "choice_id": choice}},
                "enabled": True, "primary": True,
            }
        if str(live.get("status") or "") == "ARRIVED":
            return {
                "id": "expedition_start",
                "label": "🗺️ Begin the expedition", "label_key": "flow.expedition_start",
                "api": "/api/game/command", "query": {},
                "payload": {"type": "EXPEDITION_START", "payload": {"expedition_id": eid}},
                "enabled": True, "primary": True,
            }
        return None  # still travelling — the honest answer is "wait"

    if not bool(hero.get("registered")):
        # No dead CTA and no silent fail: say why, and offer the step that unblocks it.
        return {
            "id": "awaken_commander",
            "label": "🧭 Wake your commander first", "label_key": "flow.awaken_commander",
            "api": "/api/game/command", "query": {},
            "payload": {"type": "HERO_CREATE", "payload": {}},
            "enabled": True, "primary": True,
        }

    key = _guided_expedition_key()
    village = s.get("village") if isinstance(s.get("village"), dict) else {}
    vid = str(s.get("village_id") or village.get("id") or "")
    if not key or not vid:
        return None
    return {
        "id": "expedition_send",
        "label": "🗺️ Send your commander out", "label_key": "flow.expedition_send",
        "api": "/api/game/command", "query": {},
        "payload": {"type": "EXPEDITION_SEND",
                    "payload": {"hero_id": str(hero.get("id") or f"hero_{player_id}"),
                                "expedition_key": key, "from_village_id": vid}},
        "enabled": True, "primary": True,
    }


def build_player_flow(status: Dict[str, Any], *, player_id: str) -> Dict[str, Any]:
    s = status if isinstance(status, dict) else {}
    village = s.get("village") if isinstance(s.get("village"), dict) else {}
    has_village = bool(s.get("village_id") or village.get("id"))
    queues = s.get("queues") if isinstance(s.get("queues"), dict) else {}
    build_q = queues.get("build") if isinstance(queues.get("build"), list) else []
    train_q = queues.get("train") if isinstance(queues.get("train"), list) else []
    pressure = s.get("economy_pressure") if isinstance(s.get("economy_pressure"), list) else []
    feed = s.get("player_feed") if isinstance(s.get("player_feed"), list) else []
    last_rejected = s.get("last_rejected") if isinstance(s.get("last_rejected"), dict) else None
    guide = (s.get("map_guidance") or {}).get("recommended_target") if isinstance(s.get("map_guidance"), dict) else None
    quest_rail = s.get("quest_rail") if isinstance(s.get("quest_rail"), dict) else {}
    first_combat_done = bool(quest_rail.get("first_combat_done"))
    world_progress = s.get("world_progress") if isinstance(s.get("world_progress"), dict) else {}
    target_deck = s.get("target_deck") if isinstance(s.get("target_deck"), list) else []
    mil = _militia(s)
    raid_ready = _raid_ready_militia(s)

    # How much core economy is already standing? The first hour establishes economy BEFORE the army
    # (matches goal_stack + the quest rail), so a fresh village builds a couple producers/storage first.
    buildings = village.get("buildings") if isinstance(village.get("buildings"), dict) else {}
    _ECON_ORDER = ("farm", "lumberyard", "clay_pit", "iron_mine", "warehouse")
    econ_built = sum(1 for _b in _ECON_ORDER if building_level(buildings, _b) >= 1)

    # The build suggestion: while establishing the first economy, recommend the first MISSING economy
    # producer (farm first) so the flow agrees with the quest rail + onboarding ("build farm"), NOT a
    # barracks (which economy_pressure surfaces as a low-priority `no_barracks` item). After that, the
    # most severe real bottleneck drives it.
    top_pressure = pressure[0] if pressure else None
    if has_village and econ_built < _ECONOMY_FIRST_BUILDINGS:
        rec_building = next((b for b in _ECON_ORDER if building_level(buildings, b) < 1), "farm")
    else:
        rec_building = str((top_pressure or {}).get("recommend") or "") or "farm"

    # --- phase + current goal (derived from real state, not a script) ---
    if not has_village:
        phase, goal = "spawn", {"id": "found_village", "label": "Found your village", "reason": "Your village is being founded."}
    elif quest_rail.get("all_complete"):
        # Post-chain: the guided questline is fully cleared. Do NOT fall through to the early-game
        # branches below (they would regress the goal to "train your first army"/"send your first
        # raid"). Pin the ongoing sandbox objective so a finished player always has a real next move;
        # the raid target from the deck stays drivable (see the all_complete guards further down).
        phase = "free_play"
        goal = {"id": "keep_growing", "label": "Raid camps for loot and grow your realm",
                "reason": "You've cleared the guided path — keep raiding, run dungeons, and climb the ladder."}
    elif econ_built < _ECONOMY_FIRST_BUILDINGS:
        phase = "building_economy"
        goal = {"id": "build_economy", "label": f"Build {rec_building}",
                "reason": "Build economy first (production and storage), then your army."}
    elif mil >= raid_ready and not first_combat_done:
        phase = "ready_to_raid"
        goal = {"id": "first_raid", "label": "Send your first raid on an NPC camp",
                "reason": f"You have {mil} militia — enough for a weak target. Loot will kick-start you."}
    elif top_pressure and str(top_pressure.get("severity")) == "high":
        phase = "building_economy"
        goal = {"id": "fix_economy", "label": f"Build {rec_building}",
                "reason": str(top_pressure.get("summary") or "Economy has a bottleneck.")}
    elif mil < raid_ready:
        # Without barracks, train_* is stripped later — never claim "train army" while the only
        # enabled CTA is still Build farm (split-brain: goal vs primary). Unlock barracks first.
        if building_level(buildings, "barracks") < 1:
            phase = "building_economy"
            rec_building = "barracks"
            goal = {"id": "build_barracks", "label": "Build barracks",
                    "reason": "Barracks unlock militia training — you cannot train without them."}
        else:
            phase = "training_army"
            goal = {"id": "train_army", "label": f"Train militia (you have {mil}, aim for ~{raid_ready} for first raid)",
                    "reason": "A weak army loses to NPCs — casualties are real."}
    else:
        phase = "ready_to_raid"
        goal = {"id": "first_raid", "label": "Send your first raid on an NPC camp",
                "reason": f"You have {mil} militia — enough for a weak target. Loot will kick-start you."}

    # --- contextual available actions (each carries the EXACT api + payload the backend ACCEPTS) ---
    # Invariant: never recommend an action the backend would immediately reject. Build/train are always
    # valid directions; raid/scout come from the fog-safe target deck (which already downgrades to SCOUT
    # for unscouted targets and never offers a raid with no army).
    actions: List[Dict[str, Any]] = []
    disabled_actions: List[Dict[str, Any]] = []
    actions.append({
        "id": f"build_{rec_building}", "label": f"Build {rec_building}",
        "api": "/api/game/quick/build", "query": {"building": _quick_build_id(rec_building)},
        "payload": {}, "enabled": True,
    })
    # Preflight v2 invariant: a player with NO village cannot scout/raid — the
    # quick routes fail closed (400 no_village), so the flow must not offer them.
    top_target = next((t for t in target_deck if isinstance(t, dict) and isinstance(t.get("action"), dict)), None) if has_village else None
    if mil < raid_ready + 3 and int(buildings.get("barracks") or 0) >= 1:
        actions.append({
            "id": "train_militia_3", "label": "Train 3 militia",
            "api": "/api/game/quick/train", "query": {"unit": "militia", "n": 3},
            "payload": {}, "enabled": True,
        })
    if top_target:
        ak = str(top_target.get("action_kind") or "scout")
        tile = top_target.get("tile") if isinstance(top_target.get("tile"), dict) else {}
        tx, ty = tile.get("x"), tile.get("y")
        label = (f"⚔️ Raid ({tx},{ty}) with full army ({mil})" if ak == "raid"
                 else f"🔭 Scout ({tx},{ty}) — reveal defenses")
        actions.append({
            "id": f"target_{ak}", "label": label,
            "api": str(top_target["action"].get("api") or ""), "query": {},
            "payload": top_target["action"].get("payload") or {}, "enabled": True,
        })
    elif phase == "ready_to_raid":
        # Army is ready but there is no scouted target yet -> the next move is to SCOUT (not a blind raid).
        if guide and isinstance(guide.get("tile"), dict):
            actions.append({
                "id": "scout_explore", "label": "🔭 Scout the area and find a target",
                "api": "/api/game/quick/scout", "query": {},
                "payload": {"x": guide["tile"].get("x"), "y": guide["tile"].get("y")}, "enabled": True,
            })

    # --- quest-chain layer: claim rewards, follow the chain, stop farming a cleared camp ---
    # Drives the first HOUR (not just the first loop): once the first NPC-win quest is done, the player
    # stops re-raiding the cooldown'd camp and the chain pulls them to the next objective/system; and a
    # finished quest's reward is always surfaced as the top action so collecting it is part of the loop.
    rail_claimable = quest_rail.get("claimable") if isinstance(quest_rail.get("claimable"), list) else []
    active_label = str(quest_rail.get("label") or "")
    active_desc = str(quest_rail.get("description") or "")
    active_cta = str((quest_rail.get("cta") or {}).get("action") or "") if isinstance(quest_rail.get("cta"), dict) else ""
    claim_sugg = s.get("claim_suggestion") if isinstance(s.get("claim_suggestion"), dict) else None
    market_sugg = s.get("market_suggestion") if isinstance(s.get("market_suggestion"), dict) else {}
    dungeon_sugg = s.get("dungeon_suggestion") if isinstance(s.get("dungeon_suggestion"), dict) else None
    salvage_sugg = s.get("salvage_suggestion") if isinstance(s.get("salvage_suggestion"), dict) else None
    craft_sugg = s.get("craft_suggestion") if isinstance(s.get("craft_suggestion"), dict) else None
    active_id_str = str(quest_rail.get("active_id") or "")

    # Follow the active BUILD quest: the chain asks for specific buildings in order (farm → warehouse →
    # barracks). The economy heuristic alone builds one producer then trains, so quests 3-4 stall forever.
    # Build exactly what the active quest wants so the chain advances.
    _KNOWN_BUILDINGS = {"farm", "warehouse", "barracks", "lumberyard", "clay_pit", "iron_mine",
                        "wall", "crop_field", "workshop", "market"}
    if active_id_str.startswith("t2_build_"):
        _qb = active_id_str[len("t2_build_"):]
        if _qb in _KNOWN_BUILDINGS and building_level(buildings, _qb) < 1:
            actions = [a for a in actions if not str(a.get("id", "")).startswith(("target_", "train_"))]
            actions = [a for a in actions if a.get("id") != f"build_{_qb}"]
            actions.insert(0, {"id": f"build_{_qb}", "label": f"Build {_qb}",
                               "api": "/api/game/quick/build", "query": {"building": _quick_build_id(_qb)},
                               "payload": {}, "enabled": True})
            phase = "building_economy"
            rec_building = _qb
            goal = {"id": active_id_str, "label": active_label or f"Build {_qb}",
                    "reason": active_desc or "Build the building your quest chain requires."}

    # Combat quests need barracks before train can run — otherwise the quest sits
    # on "train" while the only CTA is a leftover build_farm (goal≠primary).
    if active_id_str in ("t2_train_militia", "t2_npc_win", "t2_train_scout") and building_level(buildings, "barracks") < 1:
        actions = [a for a in actions if not str(a.get("id", "")).startswith(("target_", "train_"))]
        actions = [a for a in actions if a.get("id") != "build_barracks"]
        actions.insert(0, {
            "id": "build_barracks", "label": "Build barracks",
            "api": "/api/game/quick/build", "query": {"building": "barracks"},
            "payload": {}, "enabled": True, "primary": True,
        })
        phase = "building_economy"
        rec_building = "barracks"
        goal = {"id": "build_barracks", "label": active_label or "Build barracks",
                "reason": active_desc or "Barracks unlock training for your quest."}

    # Combat quests: train → scout → raid (target deck is authority, not build loop).
    if active_id_str in ("t2_train_militia", "t2_npc_win") and building_level(buildings, "barracks") >= 1 and not first_combat_done:
        if mil < raid_ready:
            need = max(1, raid_ready - mil)
            actions = [a for a in actions if not str(a.get("id", "")).startswith("target_")]
            actions.insert(0, {
                "id": "train_militia_5", "label": f"Train militia ({mil}/{raid_ready})",
                "label_key": "flow.train_militia_progress", "label_params": {"have": mil, "target": raid_ready},
                "api": "/api/game/quick/train", "query": {"unit": "militia", "n": need},
                "payload": {}, "enabled": True, "primary": True,
            })
            phase = "training_army"
            goal = {"id": active_id_str, "label": active_label or f"Train {raid_ready} militia",
                    "reason": active_desc or "You need an army for your first raid."}
        elif top_target and isinstance(top_target.get("action"), dict):
            ak = str(top_target.get("action_kind") or "scout")
            known = bool(top_target.get("known"))
            tile = top_target.get("tile") if isinstance(top_target.get("tile"), dict) else {}
            tx, ty = tile.get("x"), tile.get("y")
            recommended = int((top_target.get("recommended_troops") or {}).get("militia") or 0)
            # B2: clamp the guided first-raid recommendation to a reachable force so the drip-reinforced
            # tutorial camp can't turn this into an endless train-wall (recommended climbs +1.5/50t).
            if recommended:
                recommended = min(recommended, _GUIDED_FIRST_RAID_RECOMMENDED_CAP)
            if ak != "raid" and known and recommended and mil < recommended:
                # Scouted, but genuinely UNDER the camp's recommended force — the honest next step is to
                # train more, THEN strike. (Re-scouting a KNOWN target reveals nothing and burns a
                # consumable scout, so we never re-scout here.)
                actions = [a for a in actions if not str(a.get("id", "")).startswith(("build_", "train_", "target_", "scout_"))]
                actions.insert(0, {
                    "id": "train_militia_5", "label": f"Train militia ({mil}/{recommended})",
                    "label_key": "flow.train_militia_progress", "label_params": {"have": mil, "target": recommended},
                    "api": "/api/game/quick/train", "query": {"unit": "militia", "n": 2},
                    "payload": {}, "enabled": True, "primary": True,
                })
                phase = "training_army"
                goal = {"id": active_id_str, "label": active_label or "Train a stronger army",
                        "reason": active_desc or f"The camp wants ~{recommended} militia — you have {mil}. Train more, then raid."}
            elif known:
                # Scouted and at (or above) the recommended force — OR the deck already calls it a raid.
                # Offer the RAID and let the player decide (art.5, "the raid is the player's call"): the
                # same call the map-tile modal makes. Without this the deck's conservative "scout/outmatched"
                # stamp trapped the guided flow on an endless train loop, blocking the whole first battle.
                outmatched = (ak != "raid")
                actions = [a for a in actions if not str(a.get("id", "")).startswith(("build_", "train_", "target_", "scout_"))]
                if ak == "raid":
                    _raid_api = str(top_target["action"].get("api") or "/api/game/quick/raid")
                    _raid_payload = top_target["action"].get("payload") or {"x": tx, "y": ty}
                else:
                    _raid_api = "/api/game/quick/raid"
                    _raid_payload = {"x": tx, "y": ty}
                actions.insert(0, {
                    "id": "target_raid",
                    "label": str(top_target.get("headline") or f"⚔️ Raid ({tx},{ty})"),
                    "api": _raid_api, "query": {}, "payload": _raid_payload,
                    "enabled": True, "primary": True,
                })
                phase = "ready_to_raid"
                goal = {"id": active_id_str, "label": active_label or "Send your first raid",
                        "reason": active_desc or (
                            f"The camp outmatches {mil} militia — a bold strike, but the call is yours." if outmatched
                            else f"You have {mil} militia — target ({tx},{ty}) is scouted, strike now.")}
            else:
                # Not scouted yet — scout first, then a safer raid.
                actions = [a for a in actions if not str(a.get("id", "")).startswith(("build_", "train_", "target_"))]
                actions.insert(0, {
                    "id": f"target_{ak}",
                    "label": str(top_target.get("headline") or f"🔭 Scout ({tx},{ty})"),
                    "api": str(top_target["action"].get("api") or ""),
                    "query": {},
                    "payload": top_target["action"].get("payload") or {},
                    "enabled": True, "primary": True,
                })
                phase = "first_scout"
                goal = {"id": active_id_str, "label": active_label or f"Scout target ({tx},{ty})",
                        "reason": active_desc or "Scout the NPC camp first — then a safer raid."}

    # Scout the target BEFORE the raid: the chain trains a scout unit (t2_train_scout) then sends it
    # (t2_scout_target). Scouting CONSUMES a scout (scout_ops slice 2), so recommending the deck's scout
    # action with zero scouts at home just loops on a `no_scouts` reject and the raid stays unreachable.
    # Train a scout first, then promote the deck's scout action — mirrors the militia handler above.
    if active_id_str in ("t2_train_scout", "t2_scout_target") and building_level(buildings, "barracks") >= 1:
        scouts_home = int((s.get("troops") or {}).get("scout") or 0)
        if scouts_home < 1:
            actions = [a for a in actions if not str(a.get("id", "")).startswith(("target_", "scout_"))]
            actions.insert(0, {
                "id": "train_scout_1", "label": "Train a scout", "label_key": "flow.train_scout",
                "api": "/api/game/quick/train", "query": {"unit": "scout", "n": 1},
                "payload": {}, "enabled": True, "primary": True,
            })
            phase = "training_army"
            goal = {"id": active_id_str, "label": active_label or "Train a scout",
                    "reason": active_desc or "Scouting sends (and risks) a scout — train one first."}
        elif top_target and isinstance(top_target.get("action"), dict):
            ak = str(top_target.get("action_kind") or "scout")
            tile = top_target.get("tile") if isinstance(top_target.get("tile"), dict) else {}
            tx, ty = tile.get("x"), tile.get("y")
            actions = [a for a in actions if not str(a.get("id", "")).startswith(("build_", "train_", "target_"))]
            actions.insert(0, {
                "id": f"target_{ak}",
                "label": str(top_target.get("headline") or (
                    f"⚔️ Raid ({tx},{ty})" if ak == "raid" else f"🔭 Scout ({tx},{ty})")),
                "api": str(top_target["action"].get("api") or ""),
                "query": {},
                "payload": top_target["action"].get("payload") or {},
                "enabled": True, "primary": True,
            })
            phase = "ready_to_raid" if ak == "raid" else "first_scout"
            goal = {"id": active_id_str, "label": active_label or (
                f"Scout target ({tx},{ty})"),
                "reason": active_desc or "You have a scout — reveal the camp's defenses."}

    # Territory before deeper combat: when the active quest is "claim tiles", drive a one-click
    # CLAIM_TILE on the nearest free frontier tile (a non-raid objective -> target variety + growth)
    # and take priority over the raid action so the chain advances past tiles instead of farming.
    if active_cta.startswith("map:claim") and claim_sugg and first_combat_done:
        tx, ty = int(claim_sugg.get("x") or 0), int(claim_sugg.get("y") or 0)
        actions = [a for a in actions if not str(a.get("id", "")).startswith("target_")]
        actions.insert(0, {
            "id": "claim_tile", "label": f"🚩 Claim tile ({tx},{ty}) — expand territory",
            "api": "/api/game/command", "query": {},
            "payload": {"type": "CLAIM_TILE", "payload": {"x": tx, "y": ty}}, "enabled": True,
        })
        phase = "claiming_tiles"
        goal = {"id": str(quest_rail.get("active_id") or "claim_tile"),
                "label": active_label or "Claim a tile",
                "reason": active_desc or "Expand territory — claim a neighboring tile."}

    # Market second loop: one-click create / accept NPC trade (quest chain t2_create / t2_accept).
    if active_id_str == "t2_create_market_offer":
        pc = market_sugg.get("player_create") if isinstance(market_sugg.get("player_create"), dict) else None
        if isinstance(pc, dict) and pc.get("give") and pc.get("get"):
            giv, get = pc["give"], pc["get"]
            g_str = ", ".join(f"{int(v)} {k}" for k, v in sorted(giv.items()))
            r_str = ", ".join(f"{int(v)} {k}" for k, v in sorted(get.items()))
            actions = [a for a in actions if not str(a.get("id", "")).startswith("target_")]
            actions.insert(0, {
                "id": "market_create_suggested", "label": f"🛒 Post offer: {g_str} → {r_str}",
                "api": "/api/game/quick/market_create_suggested", "query": {}, "payload": {}, "enabled": True,
            })
            phase = "market"
            goal = {"id": active_id_str, "label": active_label or "Create a market offer",
                    "reason": active_desc or "Trade surplus wood for clay at the trader."}
    elif active_id_str == "t2_accept_market_offer":
        ng = market_sugg.get("npc_give") if isinstance(market_sugg.get("npc_give"), dict) else {}
        nw = market_sugg.get("npc_want") if isinstance(market_sugg.get("npc_want"), dict) else {}
        if ng and nw:
            g_str = ", ".join(f"{int(v)} {k}" for k, v in sorted(ng.items()))
            r_str = ", ".join(f"{int(v)} {k}" for k, v in sorted(nw.items()))
            actions = [a for a in actions if not str(a.get("id", "")).startswith("target_")]
            actions.insert(0, {
                "id": "market_accept_npc", "label": f"🛒 Buy from NPC: give {r_str}, get {g_str}",
                "api": "/api/game/quick/market_accept_npc", "query": {}, "payload": {}, "enabled": True,
            })
            phase = "market"
            goal = {"id": active_id_str, "label": active_label or "Accept NPC trade",
                    "reason": active_desc or "The NPC trader swaps resources — one click."}

    # Dungeon second loop: one-click enter on scouted dungeon POI.
    _dungeon_quests = {"t2_spend_dungeon_key", "t2_complete_dungeon_run"}
    _scan_sugg = s.get("dungeon_scan_suggestion") if isinstance(s.get("dungeon_scan_suggestion"), dict) else None
    if (active_id_str in _dungeon_quests or active_cta.startswith("dungeon:")) and not dungeon_sugg and _scan_sugg:
        # P5: nothing scanned yet — the rail's next step is the SCOUT, aimed at
        # the nearest dungeon POI the server computed deterministically.
        _sx, _sy = int(_scan_sugg.get("x") or 0), int(_scan_sugg.get("y") or 0)
        actions = [a for a in actions if not str(a.get("id", "")).startswith("target_")]
        # /quick/scan drives SCAN_AREA — the only command that writes the
        # scanned_tiles map_guidance reads. (/quick/scout is SCOUT_SEND, village
        # espionage: its report never scans the tile, so routing here would loop.)
        actions.insert(0, {
            "id": "scout_dungeon", "label": f"🔎 Scan the ruins ({_sx},{_sy})",
            "label_key": "flow.scout_dungeon", "label_params": {"x": _sx, "y": _sy},
            "api": "/api/game/quick/scan", "query": {},
            "payload": {"x": _sx, "y": _sy}, "enabled": True, "primary": True,
        })
        phase = "dungeon"
        goal = {"id": active_id_str or "scout_dungeon", "label": active_label or "Find the ruins",
                "reason": active_desc or "Scout the ruins before spending your key."}
    elif (active_id_str in _dungeon_quests or active_cta.startswith("dungeon:")) and dungeon_sugg:
        dx, dy = int(dungeon_sugg.get("x") or 0), int(dungeon_sugg.get("y") or 0)
        actions = [a for a in actions if not str(a.get("id", "")).startswith("target_")]
        # Gear up BEFORE entering (art. 7 calibration, 2026-07-20): the rooms
        # are tuned so a bare-militia party loses room 1 and a party that fills
        # its command capacity with gear bodies clears the run. Equipping gear
        # the player already owns is a mechanical step, so while unitgear stock
        # exists and the capacity has room for more gear bodies, arming is the
        # primary action and the dungeon door comes second.
        _fung_d = s.get("items_fungible") if isinstance(s.get("items_fungible"), dict) else {}
        _stock_id = next((str(k) for k in sorted(_fung_d or {})
                          if str(k).startswith("unitgear/") and int(_fung_d.get(k) or 0) > 0), None)
        _mg_d = village.get("militia_gear") if isinstance(village.get("militia_gear"), dict) else {}
        _gear_bodies_d = sum(max(0, int(v or 0)) for v in _mg_d.values())
        # Base command capacity (8 at hero L1). The flow has no workdir, so it
        # stops arming at the L1 floor — never above capacity (an over-capacity
        # party is rejected at the door). A leveled hero's extra slots are
        # filled with militia by the quick route, which computes the real cap.
        _cap_d = 8
        # B8: dynamic command capacity — 8 at hero L1, +1 per level (played-config default). The guided
        # dungeon party = the equipped gear bodies + exactly (cap - gear) militia, so it FILLS the cap
        # and no more (B3: 3 militia + 5 spear = 8 at L1); the rest of the army stays home. This is what
        # `dungeon_enter` carries so the client never sends the whole army into an 8-slot dungeon
        # (squad_too_large). It scales as the commander levels and the cap grows.
        _hero_lvl_d = int((s.get("hero") or {}).get("level") or 1) if isinstance(s.get("hero"), dict) else 1
        _dyn_cap_d = 8 + max(0, _hero_lvl_d - 1)
        _home_mil_d = int((s.get("troops") or {}).get("militia") or 0) if isinstance(s.get("troops"), dict) else 0
        _rec_mil_d = max(0, min(_home_mil_d, _dyn_cap_d - _gear_bodies_d))
        _vid_d = str(s.get("village_id") or village.get("id") or "")
        if _stock_id and _vid_d and _gear_bodies_d < _cap_d:
            # id carries the dungeon_ prefix ON PURPOSE: the phase sort at the
            # end of this function fronts dungeon_-prefixed actions (stable
            # sort), so gearing up stays ahead of the door it prepares for.
            actions.insert(0, {
                "id": "dungeon_gear_up",
                "label": "🛡️ Arm villagers for the dungeon",
                "label_key": "flow.equip_for_dungeon", "label_params": {},
                "api": "/api/game/command", "query": {},
                "payload": {"type": "EQUIP_VILLAGERS",
                            "payload": {"village_id": _vid_d, "unitgear_id": _stock_id, "count": 1}},
                "enabled": True, "primary": True,
            })
        actions.insert(0 if not (_stock_id and _vid_d and _gear_bodies_d < _cap_d) else 1, {
            "id": "dungeon_enter", "label": f"🏰 Enter dungeon ({dx},{dy})",
            "api": "/api/game/quick/dungeon_enter", "query": {},
            "payload": {"x": dx, "y": dy, "recommended_militia": _rec_mil_d}, "enabled": True,
        })
        phase = "dungeon"
        goal = {"id": active_id_str or "dungeon_enter", "label": active_label or "Dungeon expedition",
                "reason": active_desc or "Send a party into the ruins — loot and a report."}

    # --- objectives that had NO drivable action (audit 2026-07-18) ---------------
    # An audit of player_flow against all 18 live quests found three objectives the
    # flow never offered an action for, so the rail asked for them while the board
    # showed only the unrelated build/train fallback: the expedition, equipping gear
    # and research. Same one-click shape as dungeon_enter / market_accept_npc.

    # Expedition (art. 6): guided ONE-CLICK first run. Route choice stays a real
    # player decision in the Expedition Hall — this only drives the tutorial's own
    # run, whose key is declared by content (index.json guided_entry).
    if active_id_str == "t2_dd_expedition":
        _exp = _guided_expedition_action(s, player_id=player_id)
        if _exp:
            actions = [a for a in actions if not str(a.get("id", "")).startswith("target_")]
            actions.insert(0, _exp)
            phase = "expedition"
            goal = {"id": active_id_str, "label": active_label or "Run an expedition",
                    "reason": active_desc or "Send your commander out to bring back a dungeon key."}

    # Arm the squad (art. 7 tail). GEAR_EQUIPPED counts village.militia_gear (quests_v1.py:340-347) —
    # villagers armed with unit gear, NOT hero equipment. B3: the first t1 dungeon is calibrated for a
    # geared corridor party (~5 spear_t1). The gear is CRAFTED from the onboarding blueprint
    # (bp/unit_spear_t1, a permanent recipe unlock) — so the rail must guide FORGE, then EQUIP, up to the
    # target, or the player reaches the dungeon bare and wipes (the silent-wipe the playtest hit).
    elif active_id_str == "t2_arm_villager":
        _vid = str(s.get("village_id") or village.get("id") or "")
        _mg = village.get("militia_gear") if isinstance(village.get("militia_gear"), dict) else {}
        _equipped = int(_mg.get("unitgear/spear_t1") or 0)
        _fung = s.get("items_fungible") if isinstance(s.get("items_fungible"), dict) else {}
        _owned = int(_fung.get("unitgear/spear_t1") or 0)  # forged, not yet equipped
        if _vid and _equipped < _ARM_SQUAD_SPEAR_TARGET:
            actions = [a for a in actions if not str(a.get("id", "")).startswith("target_")]
            if (_equipped + _owned) < _ARM_SQUAD_SPEAR_TARGET:
                # Forge more spear gear from the blueprint (first forge consumes 1 bp to unlock the recipe;
                # after that it repeats for resources only — so ~5 is reachable in early gameplay).
                actions.insert(0, {
                    "id": "craft_spear",
                    "label": f"⚒️ Forge a spear ({_equipped}/{_ARM_SQUAD_SPEAR_TARGET})",
                    "label_key": "flow.craft_spear",
                    "label_params": {"have": _equipped, "target": _ARM_SQUAD_SPEAR_TARGET},
                    "api": "/api/game/command", "query": {},
                    "payload": {"type": "CRAFT_UNIT_GEAR",
                                "payload": {"village_id": _vid, "blueprint_id": "bp/unit_spear_t1", "quantity": 1}},
                    "enabled": True, "primary": True,
                })
                phase = "crafting"
                goal = {"id": active_id_str, "label": active_label or "Forge spears for your squad",
                        "reason": active_desc or "Forge spear gear from your blueprint — a geared squad clears the dungeon."}
            else:
                # Equip the forged spears onto the squad, up to the target.
                _n = min(_owned, _ARM_SQUAD_SPEAR_TARGET - _equipped)
                actions.insert(0, {
                    "id": "equip_villagers",
                    "label": f"🛡️ Arm the squad ({_equipped}/{_ARM_SQUAD_SPEAR_TARGET})",
                    "label_key": "flow.arm_squad_progress",
                    "label_params": {"have": _equipped, "target": _ARM_SQUAD_SPEAR_TARGET},
                    "api": "/api/game/command", "query": {},
                    "payload": {"type": "EQUIP_VILLAGERS",
                                "payload": {"village_id": _vid, "unitgear_id": "unitgear/spear_t1", "count": _n}},
                    "enabled": True, "primary": True,
                })
                phase = "arming"
                goal = {"id": active_id_str, "label": active_label or "Arm your squad",
                        "reason": active_desc or f"Equip your spears — a geared squad ({_ARM_SQUAD_SPEAR_TARGET}) clears the dungeon."}

    # Research (art. 8): first node the tree reports as available.
    elif active_id_str == "t2_research":
        _tree = (s.get("research_surface") or {}).get("tree") if isinstance(s.get("research_surface"), dict) else None
        _node = next((n for n in (_tree or [])
                      if isinstance(n, dict) and str(n.get("status") or "") == "available"
                      and n.get("research_key")), None)
        if _node:
            _key = str(_node.get("research_key"))
            actions = [a for a in actions if not str(a.get("id", "")).startswith("target_")]
            actions.insert(0, {
                "id": "research_start",
                "label": f"🔬 Research {str(_node.get('name') or _key)}",
                "api": "/api/game/command", "query": {},
                "payload": {"type": "RESEARCH_START", "payload": {"tech_id": _key}},
                "enabled": True, "primary": True,
            })
            phase = "research"
            goal = {"id": active_id_str, "label": active_label or "Research an upgrade",
                    "reason": active_desc or "Research unlocks permanent upgrades."}

    # Salvage / craft hook (loot loop after dungeon).
    if active_id_str == "t2_salvage_hero_gear" and salvage_sugg:
        actions = [a for a in actions if not str(a.get("id", "")).startswith("target_")]
        actions.insert(0, {
            "id": "salvage_item", "label": f"🔧 {salvage_sugg.get('label') or 'Salvage loot'}",
            "api": "/api/game/quick/salvage_suggested", "query": {}, "payload": {}, "enabled": True,
        })
        phase = "salvage"
        goal = {"id": active_id_str, "label": active_label or "Salvage gear",
                "reason": active_desc or "Dungeon loot → shards for crafting."}
    elif active_id_str == "t2_craft_from_shards" and craft_sugg:
        actions = [a for a in actions if not str(a.get("id", "")).startswith("target_")]
        actions.insert(0, {
            "id": "craft_shards", "label": f"⚒️ {craft_sugg.get('label') or 'Craft from shards'}",
            "api": "/api/game/quick/craft_shard_suggested", "query": {}, "payload": {}, "enabled": True,
        })
        phase = "craft"
        goal = {"id": active_id_str, "label": active_label or "Craft from shards",
                "reason": active_desc or "Use shards from salvaged loot."}

    # Economy unblock: when clay is the bottleneck and wood is plentiful, offer NPC trade.
    # Only after first combat — market noise must not compete with the VS1 combat loop.
    if first_combat_done and active_id_str not in ("t2_accept_market_offer", "t2_create_market_offer"):
        ng = market_sugg.get("npc_give") if isinstance(market_sugg.get("npc_give"), dict) else {}
        nw = market_sugg.get("npc_want") if isinstance(market_sugg.get("npc_want"), dict) else {}
        res = village.get("resources") if isinstance(village.get("resources"), dict) else {}
        wood, clay = int(res.get("wood") or 0), int(res.get("clay") or 0)
        need_wood = int(nw.get("wood") or 0)
        if ng and nw and wood >= need_wood + 30 and clay < 40 and not any(a.get("id") == "market_accept_npc" for a in actions):
            actions.append({
                "id": "market_accept_npc", "label": f"🛒 Trade {need_wood} wood → {ng.get('clay', 30)} clay (NPC)",
                "api": "/api/game/quick/market_accept_npc", "query": {}, "payload": {}, "enabled": True,
            })

    if first_combat_done:
        if not quest_rail.get("all_complete"):
            # Anti-farm: the cleared camp is on cooldown and is no longer the objective — drop the
            # raid/scout target action and let the active quest take over as the goal. Post-chain
            # (all_complete) there is no next quest — raiding IS the loop, so the target stays.
            actions = [a for a in actions if not str(a.get("id", "")).startswith("target_")]
        if phase == "ready_to_raid":
            phase = "questing"
            if active_label:
                goal = {"id": str(quest_rail.get("active_id") or "next_quest"), "label": active_label,
                        "reason": active_desc or "Continue the quest chain — unlock the next system."}
            guide = _quest_guidance(active_cta, active_label)
            if guide:
                actions.append(guide)

    _combat_prep = (
        not first_combat_done
        and mil < raid_ready
        and building_level(buildings, "barracks") >= 1
    )
    if rail_claimable:
        c0 = rail_claimable[0] if isinstance(rail_claimable[0], dict) else {}
        rw = c0.get("reward") if isinstance(c0.get("reward"), dict) else {}
        rew_str = ", ".join(f"+{int(v)} {k}" for k, v in rw.items() if int(v or 0) > 0)
        claim_action = {
            "id": "claim_reward", "label": f"🎁 Claim reward: {c0.get('label')}" + (f" ({rew_str})" if rew_str else ""),
            "api": "/api/game/quests/claim", "query": {},
            "payload": {"quest_id": c0.get("id")}, "enabled": True,
        }
        if phase in _CLAIM_STAYS_SECONDARY_PHASES or _combat_prep:
            # Don't interrupt economy bootstrap, pre-raid army buildup, OR a guided climax step (arm →
            # expedition → dungeon): a stale first-quest reward must not hijack current_goal/primary away
            # from "Enter dungeon" (#5 — the card and the button must tell one story). Claim stays a
            # reachable SECONDARY action; it just isn't the goal here.
            actions.append(claim_action)
        else:
            # Past the bootstrap, collecting a finished reward is the highest-value next tap; make the
            # goal AND the primary action agree.
            actions.insert(0, claim_action)
            claim_action["primary"] = True
            goal = {"id": "claim_reward", "label": f'🎁 Claim reward for "{c0.get("label")}"',
                    "reason": "This quest is complete — claim the reward and advance."}
            phase = "claiming"

    # Put the goal-aligned action FIRST so the client's primary button matches current_goal.
    _primary_prefix = {"ready_to_raid": "target_", "first_scout": "target_",
                       "free_play": "target_",
                       "training_scout": "train_scout",
                       "training_army": ("target_", "train_scout", "train_militia", "scout_"),
                       "building_economy": "build_", "spawn": "build_",
                       "questing": "guide_", "claiming": "claim_reward",
                       "claiming_tiles": "claim_tile", "market": "market_",
                       "dungeon": "dungeon_", "salvage": "salvage_",
                       "craft": "craft_"}.get(phase)
    if _primary_prefix:
        prefixes = _primary_prefix if isinstance(_primary_prefix, tuple) else (_primary_prefix,)
        actions.sort(key=lambda a: 0 if any(str(a.get("id", "")).startswith(p) for p in prefixes) else 1)

    near_future = _near_future_unlocks(
        phase=phase, feed=feed, mil=mil, first_combat_done=bool(quest_rail.get("first_combat_done")),
        raid_ready=raid_ready)

    session_moment: Dict[str, Any] = {}
    try:
        from game.mvp.session_flow_v1 import build_session_moment
        session_moment = build_session_moment(
            {
                "village_id": s.get("village_id"),
                "village": village,
                "troops": s.get("troops") if isinstance(s.get("troops"), dict) else {},
                "target_deck": target_deck,
                "quest_rail": quest_rail,
                "dungeon_suggestion": dungeon_sugg,
            },
            feed,
            int(s.get("tick") or 0),
            available_actions=actions,
            near_future_unlocks=near_future,
        )
    except (ImportError, TypeError, ValueError, KeyError):
        session_moment = {}

    # First-session pacing: combat-first — deprioritize build CTAs unless session allows it.
    if session_moment.get("suppress_build_primary"):
        build_acts = [a for a in actions if str(a.get("id", "")).startswith("build_")]
        other = [a for a in actions if not str(a.get("id", "")).startswith("build_")]
        if build_acts and other:
            actions = other + build_acts
        sm_primary = str(session_moment.get("primary_action") or "")
        if sm_primary:
            actions.sort(key=lambda a: 0 if str(a.get("id", "")) == sm_primary else 1)

    # No barracks yet — army training is UI- and quest-gated (v692/v693).
    if int(buildings.get("barracks") or 0) < 1:
        actions = [a for a in actions if not str(a.get("id", "")).startswith("train_")]

    # Anti-idle invariant: a player who exists in a ready world must ALWAYS have an enabled next action.
    # If somehow nothing is enabled, surface an explicit wait reason rather than a dead-end empty list.
    wait_reason = None
    if has_village and not any(a.get("enabled") is not False for a in actions):
        if isinstance(build_q, list) and build_q:
            wait_reason = "Build in progress — wait for completion (watch Reports)."
        elif isinstance(train_q, list) and train_q:
            wait_reason = "Training in progress — wait to finish."
        else:
            wait_reason = "Wait for the next tick and gather resources."
        actions.append({"id": "wait", "label": "⏳ Wait for next tick", "api": None,
                        "query": {}, "payload": {}, "enabled": False, "reason": wait_reason})

    # --- warnings: high/medium economy pressure + the last rejection ---
    warnings: List[Dict[str, Any]] = []
    for p in pressure:
        if str(p.get("severity")) in ("high", "medium"):
            warnings.append({"kind": str(p.get("kind") or "economy"), "summary": str(p.get("summary") or "")})
    if last_rejected and last_rejected.get("reason"):
        _rej_reason = str(last_rejected.get("reason") or "")
        if _rej_reason == "squad_too_large":
            # B8: a MANUALLY over-sent dungeon party (the guided rail already sends within cap). Surface a
            # persistent, ACTIONABLE reason — not a vanishing toast (same no-silent-stall principle as B1):
            # tell the player the command capacity and to send a smaller strike force.
            _hl_w = int((s.get("hero") or {}).get("level") or 1) if isinstance(s.get("hero"), dict) else 1
            _cap_w = 8 + max(0, _hl_w - 1)
            warnings.append({
                "kind": "squad_too_large",
                "summary": f"Too many units for the dungeon — your commander leads at most {_cap_w} "
                           f"(militia + equipped gear). Send a smaller strike force.",
            })
        else:
            warnings.append({
                "kind": "command_rejected",
                "summary": f"Last {last_rejected.get('command_type') or 'action'} rejected: {_rej_reason}",
            })

    # #4b: an inbound NPC retaliation that the player can STILL turn back outranks every quest goal —
    # surface a drivable PATROL as the primary CTA (mirrors #3's raid insert) so the guided rail leads
    # the player to cancel the strike and keep their loot instead of silently eating it. Gate on
    # threat.can_patrol (= cancellable in time AND food-affordable): PATROL is a no-op once the raiders
    # leave the warning window, and it hard-rejects for missing food — offering it in either case is a
    # dead click. Only fires with a village + an actionable strike — no flow-contract fixture sets
    # status.threat.incoming, so the quest-drivability guards are untouched. Inserted AFTER all the
    # phase/session sorts and right before the cap, so index 0 survives to the primary crown below.
    _threat = s.get("threat") if isinstance(s.get("threat"), dict) else {}
    if has_village and _threat.get("incoming") and _threat.get("can_patrol"):
        _vid = str(s.get("village_id") or village.get("id") or "")
        if _vid:
            _eta = int(_threat.get("eta_ticks") or 0)
            # Defense outranks a claimable reward this render (the loot you'd lose > the reward to bank);
            # drop claim so the cap can't front it ahead of the defense CTA. Claim returns next poll.
            actions = [a for a in actions if a.get("id") != "claim_reward"]
            actions.insert(0, {
                "id": "defend_patrol",
                "label": f"\U0001f6e1 Patrol — turn back the raiders ({_eta}t)",
                "label_key": "flow.defend_patrol",
                "label_params": {"eta": _eta},
                "api": "/api/game/command",
                "query": {},
                "payload": {"type": "PATROL", "payload": {"village_id": _vid}},
                "enabled": True,
                "primary": True,
            })
            phase = "defending"
            goal = {"id": "defend_patrol", "label": "Turn back the raiders",
                    "reason": f"An NPC raid lands in {_eta} ticks — patrol now to turn it back and keep your loot."}

    capped = _cap_actions_preserve_claim(actions, phase=phase)
    # Never put a guidance-only (api:None) chip as primary when an executable
    # action exists — that is a dead click on the Play Loop Board.
    if capped:
        exec_i = next(
            (i for i, a in enumerate(capped)
             if a.get("api") and a.get("enabled") is not False),
            None,
        )
        if exec_i is not None and exec_i > 0 and not capped[0].get("api"):
            capped.insert(0, capped.pop(exec_i))
    if capped and capped[0].get("enabled") is not False:
        for a in capped:
            a.pop("primary", None)
        capped[0]["primary"] = True
        # #5 (B7): the quest card (current_goal) and the gold button (capped[0]) must tell ONE story.
        # Keep the rich quest goal when the button is just its mechanism, but if the goal is missing —
        # or drifted to a stale 'claim_reward' while the primary is a different action (the desync the
        # expedition regression produced) — realign current_goal to the button the player actually sees.
        _prim = capped[0]
        _gid = str(goal.get("id") or "") if isinstance(goal, dict) else ""
        if _prim.get("api") and (
            not _gid or (_gid == "claim_reward" and str(_prim.get("id") or "") != "claim_reward")
        ):
            goal = {
                "id": str(_prim.get("id") or "next_step"),
                "label": _prim.get("label") or (goal.get("label") if isinstance(goal, dict) else None)
                or "Your next step",
                "reason": (goal.get("reason") if isinstance(goal, dict) else None) or "This is your next step.",
            }

    return {
        "schema": "player_flow_v1",
        "tick": int(s.get("tick") or 0),
        "player_id": str(player_id),
        "phase": phase,
        "has_village": has_village,
        "resources": village.get("resources") if isinstance(village.get("resources"), dict) else {},
        "troops": s.get("troops") if isinstance(s.get("troops"), dict) else {},
        "queues": {"build": build_q, "train": train_q},
        "current_goal": goal,
        # The first-hour direction (the rough sequence; current_goal is where the player is in it).
        "goal_stack": ["stabilize_food", "build_wood_income", "build_storage", "train_first_army",
                       "scout_weak_camp", "raid_weak_camp", "train_second_wave", "scout_medium_camp",
                       "raid_medium_camp"],
        "available_actions": capped,
        "disabled_actions": disabled_actions[:4],
        "wait_reason": wait_reason,
        "latest_results": feed[:5],
        "warnings": warnings[:4],
        "quest_rail": quest_rail,
        "world_progress": world_progress,
        "near_future_unlocks": near_future,
        "session_moment": session_moment,
    }
