"""Semantic UI label projection: label_key + label_params + fallback label for client i18n."""

from __future__ import annotations

from typing import Any, Dict, Optional

_KNOWN_BUILDINGS = frozenset({
    "farm", "warehouse", "barracks", "lumberyard", "clay_pit", "iron_mine",
    "wall", "crop_field", "workshop", "hq",
})

QUEST_TITLE_KEYS: Dict[str, str] = {
    "t2_found_village": "quest.t2_found_village",
    "t2_build_farm": "quest.t2_build_farm",
    "t2_build_warehouse": "quest.t2_build_warehouse",
    "t2_build_barracks": "quest.t2_build_barracks",
    "t2_train_militia": "quest.t2_train_militia",
    "t2_train_scout": "quest.t2_train_scout",
    "t2_scout_target": "quest.t2_scout_target",
    "t2_build_workshop": "quest.t2_build_workshop",
    "t2_build_market": "quest.t2_build_market",
    "t2_spend_dungeon_key": "quest.t2_spend_dungeon_key",
    "t2_complete_dungeon_run": "quest.t2_complete_dungeon_run",
    "t2_salvage_hero_gear": "quest.t2_salvage_hero_gear",
    "t2_craft_from_shards": "quest.t2_craft_from_shards",
    "t2_arm_villager": "quest.t2_arm_villager",
    "t2_research": "quest.t2_research",
    "t2_threat_noticed": "quest.t2_threat_noticed",
    "t2_hold_the_line": "quest.t2_hold_the_line",
    "t2_claim_first_tile": "quest.t2_claim_first_tile",
    "t2_claim_three_tiles": "quest.t2_claim_three_tiles",
    "t2_claim_five_tiles": "quest.t2_claim_five_tiles",
    "t2_pressure_reaches_wary": "quest.t2_pressure_reaches_wary",
    "t2_npc_win": "quest.t2_npc_win",
    "t2_create_market_offer": "quest.t2_create_market_offer",
    "t2_accept_market_offer": "quest.t2_accept_market_offer",
    "t2_claim_quest_reward": "quest.t2_claim_quest_reward",
    "t2_dd_expedition": "quest.t2_dd_expedition",
    "t2_keys_minted": "quest.t2_keys_minted",
    "t2_join_alliance": "quest.t2_join_alliance",
    "t2_alliance_war_action": "quest.t2_alliance_war_action",
    "t2_view_season": "quest.t2_view_season",
    "t2_claim_daily": "quest.t2_claim_daily",
    "t2_view_season_end": "quest.t2_view_season_end",
    # depths_chapter_v1.json (Phase C second beat, "d_"-prefixed).
    # Without these entries, resolveLabel's regex fallback matches only
    # /^(t2_|q[0-9B]|GUIDE_)/, so the CS locale would silently read raw
    # English titles — the C4 review caught this dead-code path.
    "d_depths_i_clear_t1": "quest.d_depths_i_clear_t1",
    "d_depths_i_craft_gear": "quest.d_depths_i_craft_gear",
    "d_depths_ii_clear_t2": "quest.d_depths_ii_clear_t2",
    "d_depths_ii_win_three_raids": "quest.d_depths_ii_win_three_raids",
    "d_depths_iii_clear_t3": "quest.d_depths_iii_clear_t3",
    "d_depths_iii_salvage": "quest.d_depths_iii_salvage",
    # open_beta_quests_v1.json (non-t2 tutorial ids)
    "q1_found_village": "quest.q1_found_village",
    "q2_build_farm_lvl1": "quest.q2_build_farm_lvl1",
    "qB1_farm_lvl2": "quest.qB1_farm_lvl2",
    "q5_train_5_militia": "quest.q5_train_5_militia",
    "qB2_win_npc_tier1": "quest.qB2_win_npc_tier1",
    "qB3_create_offer": "quest.qB3_create_offer",
    "qB4_accept_offer": "quest.qB4_accept_offer",
    "qB5_join_alliance": "quest.qB5_join_alliance",
    "qB6_season_ready": "quest.qB6_season_ready",
    # legacy alias still referenced in tick_runner
    "q3_train_5_militia": "quest.q5_train_5_militia",
}

_GUIDE_KEYS = {
    "guide_dungeon": "flow.guide_dungeon",
    "guide_market": "flow.guide_market",
    "guide_season_meta": "flow.guide_tab",
    "guide_more": "flow.guide_tab",
    "guide_inventory": "flow.guide_tab",
    "guide_quests": "flow.guide_tab",
    "guide_map": "flow.guide_tab",
}

_ACTION_REASON_KEYS: Dict[str, str] = {
    "Build in progress — wait for completion (watch Reports).": "flow.reason.build_busy",
    "Training in progress — wait to finish.": "flow.reason.train_busy",
    "Wait for the next tick and gather resources.": "flow.reason.wait_resources",
    "Build economy first (production and storage), then your army.": "flow.reason.build_economy_first",
    "A weak army loses to NPCs — casualties are real.": "flow.reason.weak_army",
    "Next system: Dungeon": "flow.reason.guide_dungeon",
    "Next system: Market": "flow.reason.guide_market",
    "Next step in the quest chain": "flow.reason.quest_chain",
    # legacy CS (still in old saves/tests)
    "Stavba probíhá — počkej na dokončení (sleduj Reports).": "flow.reason.build_busy",
    "Trénink probíhá — počkej na dokončení.": "flow.reason.train_busy",
    "Počkej na další tick a posbírej suroviny.": "flow.reason.wait_resources",
    "Nejdřív postav ekonomiku (produkci a sklad), pak armádu.": "flow.reason.build_economy_first",
    "Slabá armáda u NPC prohraje — ztráty jsou reálné.": "flow.reason.weak_army",
    "Další systém: Dungeon": "flow.reason.guide_dungeon",
    "Další systém: Trh": "flow.reason.guide_market",
    "Další krok v questovém řetězci": "flow.reason.quest_chain",
}

_REJECT_REASON_KEYS = frozenset({
    "food_deficit", "insufficient_resources", "not_enough_resources", "insufficient_food",
    "no_troops", "not_enough_troops", "cooldown", "newbie_protection", "missing_village",
    "no_village", "missing_building", "build_in_progress", "bad_json", "invalid_payload",
    "target_not_found", "no_scouts",
})

ACTION_TYPE_LABEL_KEYS: Dict[str, str] = {
    "ATTACK": "reject.cmd.ATTACK",
    "RAID": "reject.cmd.RAID",
    "BUILD": "reject.cmd.BUILD_START",
    "VILLAGE_BUILD_START": "reject.cmd.BUILD_START",
    "TRAIN": "reject.cmd.TRAIN_START",
    "SCOUT_SEND": "reject.cmd.SCOUT_SEND",
    "TRAVEL_START": "reject.cmd.TRAVEL_START",
    "HERO_CREATE": "reject.cmd.HERO_CREATE",
}

FEED_TITLE_ALIASES: Dict[str, str] = {
    "Found Village": "quest.q1_found_village",
}


def _set_label_fields(item: Dict[str, Any], *, key: str, params: Optional[Dict[str, Any]] = None) -> None:
    item["label_key"] = key
    if params:
        item["label_params"] = params


def _building_level(buildings: Dict[str, Any], building: str) -> int:
    try:
        return int(buildings.get(building) or 0) + 1
    except (TypeError, ValueError):
        return 1


def _tile_params(action: Dict[str, Any]) -> Dict[str, Any]:
    payload = action.get("payload") if isinstance(action.get("payload"), dict) else {}
    inner = payload.get("payload") if isinstance(payload.get("payload"), dict) else payload
    return {"x": inner.get("x") or payload.get("x"), "y": inner.get("y") or payload.get("y")}


def enrich_flow_action(action: Dict[str, Any], *, buildings: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Attach label_key/label_params to a player_flow action when mappable."""
    if not isinstance(action, dict):
        return action
    blds = buildings if isinstance(buildings, dict) else {}
    aid = str(action.get("id") or "")
    label = str(action.get("label") or "")

    if aid.startswith("build_"):
        building = aid[6:]
        if building in _KNOWN_BUILDINGS:
            _set_label_fields(action, key=f"flow.build_{building}", params={"level": _building_level(blds, building)})
        else:
            _set_label_fields(action, key="flow.build", params={"building": building})
    elif aid == "train_militia_3":
        _set_label_fields(action, key="flow.train_militia", params={"n": 3})
    elif aid.startswith("target_scout"):
        _set_label_fields(action, key="flow.scout_target", params=_tile_params(action))
    elif aid.startswith("target_raid"):
        payload = action.get("payload") if isinstance(action.get("payload"), dict) else {}
        mil = payload.get("militia")
        tp = _tile_params(action)
        if mil is None:
            # The guided "bold strike" branch (player_flow_v1.py:488) omits an explicit militia
            # count — the client sends the full home army — so there is no number to show. Use the
            # count-free label instead of interpolating the literal "null" into "with {n} militia".
            _set_label_fields(action, key="flow.raid_target_nocount", params=tp)
        else:
            tp["n"] = mil
            _set_label_fields(action, key="flow.raid_target", params=tp)
    elif aid == "scout_explore":
        _set_label_fields(action, key="flow.scout_explore", params=_tile_params(action))
    elif aid == "claim_tile":
        _set_label_fields(action, key="flow.claim_tile", params=_tile_params(action))
    elif aid == "market_create_suggested":
        _set_label_fields(action, key="flow.market_create", params={})
    elif aid == "market_accept_npc":
        _set_label_fields(action, key="flow.market_accept_npc", params={})
    elif aid == "dungeon_enter":
        _set_label_fields(action, key="flow.dungeon_enter", params=_tile_params(action))
    elif aid == "salvage_item":
        _set_label_fields(action, key="flow.salvage_item", params={})
    elif aid == "craft_shards":
        _set_label_fields(action, key="flow.craft_shards", params={})
    elif aid in _GUIDE_KEYS:
        tab = aid[6:] if aid.startswith("guide_") else ""
        _set_label_fields(action, key=_GUIDE_KEYS[aid], params={"tab": tab})
    elif aid == "claim_reward":
        qid = (action.get("payload") or {}).get("quest_id") if isinstance(action.get("payload"), dict) else None
        _set_label_fields(action, key="flow.claim_reward", params={"quest": str(qid or "")})
    elif aid == "wait":
        _set_label_fields(action, key="flow.wait", params={})

    reason = str(action.get("reason") or "")
    if reason in _ACTION_REASON_KEYS:
        action["reason_key"] = _ACTION_REASON_KEYS[reason]
    elif reason and reason in _REJECT_REASON_KEYS:
        action["reason_key"] = "reject." + reason

    if label and "label" not in action:
        action["label"] = label
    return action


def enrich_goal(goal: Dict[str, Any], *, buildings: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if not isinstance(goal, dict):
        return goal
    gid = str(goal.get("id") or "")
    blds = buildings if isinstance(buildings, dict) else {}

    if gid.startswith("t2_build_"):
        building = gid[len("t2_build_"):]
        if building in _KNOWN_BUILDINGS:
            _set_label_fields(goal, key=f"flow.build_{building}", params={"level": _building_level(blds, building)})
    elif gid.startswith("build_") or gid in ("build_economy", "fix_economy"):
        building = gid[6:] if gid.startswith("build_") else str(goal.get("label") or "").split()[-1]
        for b in _KNOWN_BUILDINGS:
            if b in gid or b in str(goal.get("label") or ""):
                building = b
                break
        if building in _KNOWN_BUILDINGS:
            _set_label_fields(goal, key=f"flow.build_{building}", params={"level": _building_level(blds, building)})
    elif gid == "train_army":
        _set_label_fields(goal, key="flow.train_army", params={})
    elif gid == "first_raid":
        _set_label_fields(goal, key="flow.first_raid", params={})
    elif gid == "found_village":
        _set_label_fields(goal, key="flow.found_village", params={})
    elif gid == "claim_reward":
        _set_label_fields(goal, key="flow.claim_reward", params={})
    elif gid == "claim_tile" or gid.startswith("t2_claim_"):
        _set_label_fields(goal, key="flow.claim_tile_goal", params={})
    elif gid in ("t2_create_market_offer", "t2_accept_market_offer"):
        _set_label_fields(goal, key="flow.market_goal", params={})
    elif gid in ("dungeon_enter"):
        _set_label_fields(goal, key="flow.dungeon_goal", params={})
    elif gid == "t2_salvage_hero_gear":
        _set_label_fields(goal, key="flow.salvage_goal", params={})
    elif gid == "t2_craft_from_shards":
        _set_label_fields(goal, key="flow.craft_goal", params={})
    elif qk := QUEST_TITLE_KEYS.get(gid):
        goal["label_key"] = qk

    return goal


def enrich_flow_payload(
    payload: Dict[str, Any],
    *,
    buildings: Optional[Dict[str, Any]] = None,
    resources: Optional[Dict[str, Any]] = None,
    village: Optional[Dict[str, Any]] = None,
    player: Optional[Dict[str, Any]] = None,
    world_rules: Optional[Dict[str, Any]] = None,
    world: Optional[Dict[str, Any]] = None,
    world_config: Optional[Dict[str, Any]] = None,
    ruleset_params: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Post-process player_flow_v1 payload with semantic label keys."""
    if not isinstance(payload, dict):
        return payload
    blds = buildings if isinstance(buildings, dict) else {}
    res = resources if isinstance(resources, dict) else {}
    v = village if isinstance(village, dict) else {}
    if not v and (blds or res):
        v = {"buildings": blds, "resources": res}
    elif isinstance(v, dict) and blds and "buildings" not in v:
        v = dict(v)
        v["buildings"] = blds
    if isinstance(v, dict) and res and "resources" not in v:
        v = dict(v)
        v["resources"] = res
    wr = world_rules if isinstance(world_rules, dict) else {}
    w = world if isinstance(world, dict) else {}
    wc = world_config if isinstance(world_config, dict) else {}
    rp = ruleset_params if isinstance(ruleset_params, dict) else {}

    acts = payload.get("available_actions")
    if isinstance(acts, list):
        from game.mvp.player_flow_actions_v1 import enrich_action_economy
        enriched = []
        for a in acts:
            base = enrich_flow_action(dict(a) if isinstance(a, dict) else a, buildings=blds)
            enriched.append(
                enrich_action_economy(
                    base,
                    buildings=blds,
                    resources=res,
                    village=v,
                    player=player,
                    world_rules=wr,
                    world=w,
                    world_config=wc,
                    ruleset_params=rp,
                )
            )
        payload["available_actions"] = enriched

    goal = payload.get("current_goal")
    if isinstance(goal, dict):
        payload["current_goal"] = enrich_goal(dict(goal), buildings=blds)

    nfu = payload.get("near_future_unlocks")
    if isinstance(nfu, list):
        _nfu_keys = {
            "first_blood": "flow.first_blood",
            "dungeon_rumor": "flow.dungeon_rumor",
            "loot_chain": "flow.loot_chain",
            "hero_loop": "flow.hero_loop",
        }
        for u in nfu:
            if isinstance(u, dict) and u.get("id") in _nfu_keys:
                _set_label_fields(u, key=_nfu_keys[str(u["id"])], params={})

    qr = payload.get("quest_rail")
    if isinstance(qr, dict):
        qid = str(qr.get("active_id") or "")
        if qid in QUEST_TITLE_KEYS:
            qr["label_key"] = QUEST_TITLE_KEYS[qid]
        nxt_id = str(qr.get("next_preview_id") or "")
        if nxt_id in QUEST_TITLE_KEYS:
            qr["next_preview_key"] = QUEST_TITLE_KEYS[nxt_id]
        claimable = qr.get("claimable")
        if isinstance(claimable, list):
            for c in claimable:
                if not isinstance(c, dict):
                    continue
                cid = str(c.get("id") or "")
                if cid in QUEST_TITLE_KEYS:
                    c["title_key"] = QUEST_TITLE_KEYS[cid]

    return payload


DECK_TITLE_KEYS: Dict[str, str] = {
    "unknown_camp": "deck.title.unknown_camp",
    "unknown_village": "deck.title.unknown_village",
    "unknown_target": "deck.title.unknown_target",
    "weak_camp": "deck.title.weak_camp",
    "medium_camp": "deck.title.medium_camp",
    "strong_camp": "deck.title.strong_camp",
    "npc_camp": "deck.title.npc_camp",
    "rival_village": "deck.title.rival_village",
    "weak_npc": "deck.title.weak_npc",
    "npc_camp_label": "deck.label.npc_camp",
    "rival_label": "deck.label.rival_village",
}

_CZ_DECK_TITLE_TO_SLOT: Dict[str, str] = {
    "Neznámý tábor": "unknown_camp",
    "Neznámá vesnice": "unknown_village",
    "Neznámý cíl": "unknown_target",
    "Slabý zásobovací tábor": "weak_camp",
    "Opevněný tábor": "medium_camp",
    "Silná NPC posádka": "strong_camp",
    "NPC tábor": "npc_camp",
    "Soupeřova vesnice": "rival_village",
    "Slabý NPC camp": "weak_npc",
    "NPC camp": "npc_camp_label",
}


def _deck_title_slot(item: Dict[str, Any]) -> str:
    flavor = item.get("target_flavor") if isinstance(item.get("target_flavor"), dict) else {}
    title = str(flavor.get("title") or item.get("label") or item.get("headline") or "")
    if title in _CZ_DECK_TITLE_TO_SLOT:
        return _CZ_DECK_TITLE_TO_SLOT[title]
    kind = str(item.get("kind") or "")
    known = bool(item.get("known"))
    risk = str(item.get("risk") or "")
    if not known:
        if kind == "npc_camp":
            return "unknown_camp"
        if kind == "rival_village":
            return "unknown_village"
        return "unknown_target"
    if kind == "npc_camp":
        if risk == "low":
            return "weak_camp"
        if risk == "medium":
            return "medium_camp"
        if risk == "high":
            return "strong_camp"
        return "npc_camp"
    if kind == "rival_village":
        return "rival_village"
    if kind == "npc_camp" and risk == "low":
        return "weak_npc"
    return "unknown_target"


MAP_REASON_KEYS: Dict[str, str] = {
    "GUIDE_NEAREST_UNEXPLORED": "map.reason.nearest_unexplored",
    "GUIDE_QUEST_TARGET": "map.reason.quest_target",
    "GUIDE_FIND_DUNGEON_WITH_KEY": "map.reason.find_dungeon",
    "GUIDE_GET_KEY_FOR_DUNGEON": "map.reason.get_dungeon_key",
    "GUIDE_GO_DUNGEON_NOW": "map.reason.go_dungeon",
    "GUIDE_HAS_DUNGEON_KEY": "map.reason.has_dungeon_key",
    "GUIDE_FIRST_COMBAT_TARGET": "map.reason.first_combat_target",
}


def enrich_map_guidance(mg: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(mg, dict):
        return mg
    rt = mg.get("recommended_target")
    if isinstance(rt, dict):
        codes = rt.get("reason_codes") if isinstance(rt.get("reason_codes"), (list, tuple)) else []
        if codes:
            code = str(codes[0] or "")
            if code in MAP_REASON_KEYS:
                _set_label_fields(rt, key=MAP_REASON_KEYS[code], params={})
    return mg


def enrich_feed_item(item: Dict[str, Any]) -> Dict[str, Any]:
    """Attach label_key/title_key for raw report feed strings."""
    if not isinstance(item, dict):
        return item
    at = str(item.get("action_type") or item.get("kind") or "").strip()
    if at in ACTION_TYPE_LABEL_KEYS:
        _set_label_fields(item, key=ACTION_TYPE_LABEL_KEYS[at], params={})
    title = str(item.get("title") or item.get("summary") or "").strip()
    if title in FEED_TITLE_ALIASES:
        item["title_key"] = FEED_TITLE_ALIASES[title]
    return item


def enrich_status_labels(status: Dict[str, Any]) -> Dict[str, Any]:
    """Client-facing label projection on full status reads (play shell uses status.player_flow)."""
    if not isinstance(status, dict):
        return status
    v = status.get("village") if isinstance(status.get("village"), dict) else {}
    blds = v.get("buildings") if isinstance(v.get("buildings"), dict) else {}
    res = v.get("resources") if isinstance(v.get("resources"), dict) else {}
    pc = status.get("production_context") if isinstance(status.get("production_context"), dict) else {}
    world = status.get("world") if isinstance(status.get("world"), dict) else {}
    pid = str(status.get("player_id") or "")
    player = {"id": pid, "faction_id": status.get("faction_id")} if pid else None
    pf = status.get("player_flow")
    if isinstance(pf, dict):
        status["player_flow"] = enrich_flow_payload(
            dict(pf),
            village=v,
            buildings=blds,
            resources=res,
            player=player,
            world_rules={},
            world=world,
            world_config=pc.get("world_config") if isinstance(pc.get("world_config"), dict) else {},
            ruleset_params=pc.get("ruleset_params") if isinstance(pc.get("ruleset_params"), dict) else {},
        )
    mg = status.get("map_guidance")
    if isinstance(mg, dict):
        status["map_guidance"] = enrich_map_guidance(dict(mg))
    deck = status.get("target_deck")
    if isinstance(deck, list):
        status["target_deck"] = [enrich_ui_target(dict(t)) if isinstance(t, dict) else t for t in deck]
    sal = status.get("salvage_suggestion")
    if isinstance(sal, dict):
        s = dict(sal)
        _set_label_fields(s, key="flow.salvage_item", params={})
        status["salvage_suggestion"] = s
    craft = status.get("craft_suggestion")
    if isinstance(craft, dict):
        c = dict(craft)
        _set_label_fields(c, key="flow.craft_shards", params={})
        status["craft_suggestion"] = c
    feed = status.get("player_feed")
    if isinstance(feed, list):
        status["player_feed"] = [
            enrich_feed_item(dict(f)) if isinstance(f, dict) else f for f in feed
        ]
    lar = status.get("last_action_report")
    if isinstance(lar, dict):
        at = str(lar.get("action_type") or "").strip()
        if at in ACTION_TYPE_LABEL_KEYS:
            lar2 = dict(lar)
            _set_label_fields(lar2, key=ACTION_TYPE_LABEL_KEYS[at], params={})
            status["last_action_report"] = lar2
    rs = status.get("research_surface")
    if isinstance(rs, dict):
        rs2 = dict(rs)
        cat = rs2.get("catalog")
        if isinstance(cat, list):
            rs2["catalog"] = [
                dict(c) if isinstance(c, dict) else c for c in cat
            ]
            for entry in rs2["catalog"]:
                if isinstance(entry, dict) and entry.get("research_key"):
                    rk = str(entry["research_key"])
                    if not entry.get("label_key"):
                        entry["label_key"] = f"research.{rk}"
        status["research_surface"] = rs2
    return status


# Tutorial questline (tutorial_questline_vs1.json) steps whose description + CTA
# copy is mirrored into i18n (quest.<id>.desc / quest.<id>.cta). Titles already
# localize via QUEST_TITLE_KEYS. A guard test enforces
# TUTORIAL_QUEST_COPY_IDS == the tutorial JSON's id set exactly (1:1).
TUTORIAL_QUEST_COPY_IDS = frozenset({
    "t2_found_village", "t2_build_farm", "t2_build_barracks", "t2_train_militia",
    "t2_train_scout", "t2_scout_target", "t2_build_workshop", "t2_build_market", "t2_arm_villager",
    "t2_research", "t2_threat_noticed", "t2_dd_expedition",
    "t2_npc_win", "t2_spend_dungeon_key", "t2_complete_dungeon_run",
    "t2_salvage_hero_gear", "t2_craft_from_shards",
    "t2_create_market_offer", "t2_accept_market_offer",
})

# Phase C depths chapter (depths_chapter_v1.json). Same pattern as tutorials:
# each quest ships with .desc + .cta i18n keys and needs enrich_quest_item
# to set desc_key + cta.label_key on the /api/game/quests response items so
# the modal localizes in cs. Kept as a separate set so the tutorial 1:1
# guard (test_every_tutorial_step_is_covered) stays honest.
DEPTHS_QUEST_COPY_IDS = frozenset({
    "d_depths_i_clear_t1", "d_depths_i_craft_gear",
    "d_depths_ii_clear_t2", "d_depths_ii_win_three_raids",
    "d_depths_iii_clear_t3", "d_depths_iii_salvage",
})

# Union used by enrich_quest_item so a single lookup handles both.
_QUEST_COPY_IDS = TUTORIAL_QUEST_COPY_IDS | DEPTHS_QUEST_COPY_IDS


def enrich_quest_item(item: Dict[str, Any]) -> Dict[str, Any]:
    """Add title_key/desc_key + CTA label_key for known tutorial + depths quests;
    keep the English title/description/label as fallback so nothing regresses."""
    if not isinstance(item, dict):
        return item
    qid = str(item.get("id") or "")
    if qid in QUEST_TITLE_KEYS:
        item["title_key"] = QUEST_TITLE_KEYS[qid]
    if qid in _QUEST_COPY_IDS:
        item.setdefault("desc_key", f"quest.{qid}.desc")
        cta = item.get("cta")
        if isinstance(cta, dict) and cta.get("label"):
            cta.setdefault("label_key", f"quest.{qid}.cta")
    return item


def enrich_ui_target(item: Dict[str, Any]) -> Dict[str, Any]:
    """Add label projection for map/home target cards."""
    if not isinstance(item, dict):
        return item
    ak = str(item.get("action_kind") or "")
    tile = item.get("tile") if isinstance(item.get("tile"), dict) else {}
    if ak == "scout" and tile:
        _set_label_fields(item, key="flow.scout_target", params={"x": tile.get("x"), "y": tile.get("y")})
    elif ak == "raid" and tile:
        _set_label_fields(item, key="flow.raid_target", params={"x": tile.get("x"), "y": tile.get("y")})
    slot = _deck_title_slot(item)
    title_key = DECK_TITLE_KEYS.get(slot)
    if title_key:
        _set_label_fields(item, key=title_key, params={})
    known = bool(item.get("known"))
    if not known and title_key:
        item["headline_key"] = "deck.headline.scout_first"
        item["headline_params"] = {"title_key": title_key}
    elif title_key:
        item["headline_key"] = title_key
    headline = item.get("headline") or item.get("label")
    if headline and "label" not in item:
        item["label"] = headline
    return item
