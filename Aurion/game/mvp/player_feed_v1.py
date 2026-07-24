"""Player feed (Blok 641): one truthful, completion-aware activity feed for a player.

The frontend should NOT have to reconstruct "what happened" from three sources. This projects the
append-only event log (READ-ONLY; never truth) plus the already-computed recent reports into ONE
chronological feed of meaningful, player-facing outcomes, each tagged with a lifecycle status:

    status = "completed" | "failed"   (the feed is the *result* layer; "accepted"/"in_progress"
                                        live in last_action_report + status.queues respectively)

Event -> feed mapping (truthful: amounts/levels come from the COMPLETION event, not the request):
    BUILD_FINISHED      -> "✅ Built {building} Lv{level} completed."
    TRAIN_COMPLETE      -> "✅ Training complete: +{amount} {unit}."        (amount = what was ACTUALLY trained)
    SCOUT_REPORT        -> "🔭 Scout reached ({x},{y}): {terrain}…"  (real tile intel)
    COMMAND_REJECTED    -> "⛔ {command} rejected: {human_hint}"        (status=failed)
    + battle reports (from reports_recent) -> "⚔️ Raid vyřešen … loot {n}"

Pure function (no IO) so it is trivially testable; the caller passes a bounded event tail.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from game.mvp.unit_economy import unit_train_cost

# Localized reason fallbacks when an event carries no human_hint (mirrors play.html REJECT_REASONS).
_REJECT_EN = {
    "food_deficit": "not enough food — build a Crop Field 🌾",
    "insufficient_resources": "not enough resources",
    "not_enough_resources": "not enough resources",
    "insufficient_food": "not enough food — build a Crop Field 🌾",
    "no_troops": "not enough troops",
    "not_enough_troops": "not enough troops",
    "cooldown": "action on cooldown",
    "newbie_protection": "target has newbie protection",
    "missing_building": "missing required building",
    "build_in_progress": "already building something",
}


def _belongs(payload: Dict[str, Any], player_id: str, owned: set) -> bool:
    if not isinstance(payload, dict):
        return False
    if str(payload.get("player_id") or "") == player_id:
        return True
    if str(payload.get("attacker_id") or "") == player_id:
        return True
    if str(payload.get("village_id") or "") in owned:
        return True
    if str(payload.get("from") or "") in owned:
        return True
    return False


def _combat_target_display(target: str, *, target_x: Optional[int], target_y: Optional[int],
                            target_name: Optional[str] = None) -> str:
    """Human name for a raid headline: the same deterministic threat name shown
    on the map/target deck for this tile, not the raw village id (e.g.
    "npc_village_0" or, for a real player, "v_007"). target_deck_v1's NPC ids
    are tile-based ("npc_camp_{x}_{y}"), battle reports carry a village-based
    id — reconstruct the tile-based id from known coords so the SAME name is
    computed both places. A raid against a real player has no threat-name
    generator (that would misname someone's home) — use their own village
    name instead, the same identity target_deck_v1 now shows on the map."""
    if target.startswith("npc_") and target_x is not None and target_y is not None:
        from game.mvp.target_deck_v1 import threat_name_for
        tname = threat_name_for(f"npc_camp_{target_x}_{target_y}", "npc_camp")
        if tname:
            return tname
    elif target_name:
        return str(target_name)
    return target


def _build_combat_outcome(
    r: Dict[str, Any], *, pid: str, won: bool, lost: bool,
    target_x: Optional[int] = None, target_y: Optional[int] = None,
    target_name: Optional[str] = None,
) -> Dict[str, Any]:
    """Structured combat outcome card (presentation only — does not change reward truth)."""
    loot = r.get("loot") if isinstance(r.get("loot"), dict) else {}
    loot_parts = [f"{int(v)} {k}" for k, v in sorted(loot.items()) if int(v or 0) > 0]
    loot_total = r.get("loot_total")
    if not loot_parts and isinstance(loot_total, int) and loot_total > 0:
        loot_parts = [str(loot_total)]
    hero_xp_gain = int(r.get("hero_xp_gain") or 0)
    if hero_xp_gain > 0:
        loot_parts.append(f"+{hero_xp_gain} commander XP")
    losses = r.get("attacker_losses") if isinstance(r.get("attacker_losses"), dict) else {}
    survivors = r.get("survivors") if isinstance(r.get("survivors"), dict) else {}
    loss_parts = [f"{int(v)} {k}" for k, v in sorted(losses.items()) if int(v or 0) > 0]
    surv_parts = [f"{int(v)} {k}" for k, v in sorted(survivors.items()) if int(v or 0) > 0]

    # Net value (Polish Fáze 2): "did this pay off?" — grounded in real numbers only.
    # loot and unit_train_cost are both denominated in the same resource basket
    # (wood/clay/iron/food), so summing them is a real cost basis, not an invented weight.
    loot_value = sum(int(v or 0) for v in loot.values() if isinstance(v, (int, float)))
    loss_value = sum(
        sum(unit_train_cost(unit, amount=int(n)).values())
        for unit, n in losses.items() if isinstance(n, int) and n > 0
    )
    net_value = int(loot_value - loss_value)
    target = str(r.get("to") or r.get("target_id") or "target")
    target_display = _combat_target_display(target, target_x=target_x, target_y=target_y, target_name=target_name)
    verdict = "Victory" if won else ("Defeat" if lost else "Resolved")
    headline = f"{verdict}: {target_display} broken" if won else (
        f"{verdict}: defenders held at {target_display}" if lost else f"{verdict} at {target_display}")
    body_parts: List[str] = []
    if loss_parts:
        body_parts.append("Losses: " + ", ".join(loss_parts))
    if surv_parts:
        body_parts.append("Survived: " + ", ".join(surv_parts))
    if loot_parts:
        body_parts.append("Loot: " + ", ".join(loot_parts))
    found = r.get("items_found") if isinstance(r.get("items_found"), list) else []
    if found:
        body_parts.append("Found: " + ", ".join(str(x) for x in found[:3]))
    fb = r.get("first_blood") if isinstance(r.get("first_blood"), dict) else None
    first_blood_card: Dict[str, Any] = {}
    if fb and str(fb.get("schema") or "") == "first_blood_reward_v1":
        fb_res = fb.get("resources") if isinstance(fb.get("resources"), dict) else {}
        fb_parts = [f"+{int(v)} {k}" for k, v in sorted(fb_res.items()) if int(v or 0) > 0]
        hxp = int(fb.get("hero_xp") or 0)
        if hxp > 0:
            fb_parts.append(f"+{hxp} hero XP")
        if fb_parts:
            body_parts.append("🩸 First blood: " + ", ".join(fb_parts))
        first_blood_card = {
            "resources": dict(fb_res),
            "hero_xp": hxp,
            "unlock_hint": str(fb.get("unlock_hint") or ""),
        }
    unlocks: List[str] = []
    if won and str(target).startswith("npc_"):
        unlocks.append("first_blood_progress")
        unlocks.append("hero_xp_hint")
    next_step = ("Scout a stronger camp or invest loot in barracks."
                 if won else "Train more units or try a weaker target.")
    if first_blood_card.get("unlock_hint"):
        next_step = str(first_blood_card["unlock_hint"])
    out: Dict[str, Any] = {
        "schema": "combat_outcome_v1",
        "verdict": verdict,
        "headline": headline,
        "body": " · ".join(body_parts) if body_parts else "",
        "units_returned": dict(survivors),
        "units_lost": dict(losses),
        "loot_gained": loot if loot else ({"total": int(loot_total)} if isinstance(loot_total, int) else {}),
        "hero_xp_gain": hero_xp_gain,
        "net_value": net_value,
        "unlocks": unlocks,
        "next_step": next_step,
    }
    if first_blood_card:
        out["first_blood"] = first_blood_card
    # First-win loot floor (2026-07-13): forward the bounty marker so the
    # combat outcome UI can surface a "🎁 First raid bounty" chip line.
    fwb = r.get("first_win_bounty") if isinstance(r.get("first_win_bounty"), dict) else None
    if fwb:
        topup = fwb.get("topup") if isinstance(fwb.get("topup"), dict) else {}
        out["first_win_bounty"] = {
            "topup": {str(k): int(v or 0) for k, v in (topup or {}).items() if int(v or 0) > 0},
            "floor": int(fwb.get("floor") or 0),
        }
    return out


def build_player_feed(
    *,
    events: List[Dict[str, Any]],
    reports_recent: Optional[List[Dict[str, Any]]],
    player_id: str,
    owned_village_ids: Any,
    limit: int = 15,
    villages: Optional[Dict[str, Any]] = None,
    player_militia: int = 0,
) -> List[Dict[str, Any]]:
    pid = str(player_id)
    owned = set(str(v) for v in (owned_village_ids or []))
    items: List[Dict[str, Any]] = []

    for e in events or []:
        if not isinstance(e, dict):
            continue
        t = str(e.get("type") or "")
        p = e.get("payload") if isinstance(e.get("payload"), dict) else {}
        tick = int(e.get("execute_tick") or 0)
        eid = str(e.get("id") or "")
        if t not in ("BUILD_FINISHED", "TRAIN_COMPLETE", "SCOUT_REPORT", "COMMAND_REJECTED",
                     "QUEST_REWARD_CLAIMED", "RETALIATION_CANCELLED"):
            continue
        if not _belongs(p, pid, owned):
            continue

        if t == "RETALIATION_CANCELLED":
            # C8.1 (#6): an early PATROL turned the raiders back — one player-facing feed item, NO
            # battle report (no fight happened). Title/summary are label keys (EN/CS); the technical
            # ids live only in proof.
            item_c: Dict[str, Any] = {
                "kind": "RETALIATION_CANCELLED", "status": "completed", "tick": tick, "id": eid,
                "retaliation_id": str(p.get("retaliation_id") or ""),
                "title_key": "reports.retaliationCancelledTitle",
                "summary_key": "reports.retaliationCancelledSummary",
                "summary_params": {"food": int(p.get("food_cost") or 0),
                                   "before": int(p.get("threat_before") or 0),
                                   "after": int(p.get("threat_after") or 0)},
                # ASCII fallback only (UI must prefer the keys).
                "summary": "Patrol turned the raiders back.",
                "next_action": {"label_key": "report.action.inspect_map", "tab": "map"},
                "proof": {"id": str(p.get("cancellation_id") or eid),
                          "retaliation_id": str(p.get("retaliation_id") or "")},
            }
            items.append(item_c)
            continue

        if t == "BUILD_FINISHED":
            bld = str(p.get("building") or "?")
            lvl = p.get("level_to")
            item: Dict[str, Any] = {
                "kind": "BUILD_FINISHED", "status": "completed", "tick": tick, "id": eid,
                "summary": f"✅ Built {bld}" + (f" Lv{int(lvl)}" if isinstance(lvl, int) else "") + " completed.",
                "summary_key": "feed.buildFinished" if isinstance(lvl, int) else "feed.buildFinishedNoLvl",
                "summary_params": ({"building": bld, "level": int(lvl)} if isinstance(lvl, int) else {"building": bld}),
                "next_hint": "Build another building or train units.",
                "next_hint_key": "feed.hint.buildNext",
            }
            if bld in ("farm", "crop_field", "lumberyard", "clay_pit", "iron_mine"):
                item["next_action"] = {
                    "label_key": "report.action.open_fields",
                    "label_params": {"building": bld},
                    "tab": "village",
                    "building": bld,
                }
            elif bld == "barracks":
                item["next_action"] = {"label_key": "report.action.train_militia", "tab": "army"}
            elif bld == "warehouse":
                item["next_action"] = {
                    "label_key": "report.action.build_field",
                    "tab": "village",
                    "building": "farm",
                }
            else:
                item["next_action"] = {"label_key": "report.action.build_next", "tab": "village"}
            items.append(item)
        elif t == "TRAIN_COMPLETE":
            amt = int(p.get("amount") or 0)
            unit = str(p.get("unit") or "units")
            item = {
                "kind": "TRAIN_FINISHED", "status": "completed", "tick": tick, "id": eid,
                "summary": f"✅ Training complete: +{amt} {unit}.",
                "summary_key": "feed.trainComplete",
                "summary_params": {"amount": amt, "unit": unit},
                "next_hint": "Send units to scout or raid.",
                "next_hint_key": "feed.hint.trainNext",
                "next_action": {
                    "label_key": "report.action.open_map",
                    "tab": "map",
                },
            }
            if int(player_militia or 0) + amt >= 2:
                item["next_action"] = {
                    "label_key": "report.action.scout_next",
                    "api": "/api/game/quick/scout",
                    "query": {},
                    "payload": {"x": 1, "y": 0},
                }
            items.append(item)
        elif t == "QUEST_REWARD_CLAIMED":
            qid = str(p.get("quest_id") or p.get("step_id") or "quest")
            items.append({
                "kind": "QUEST_REWARD_CLAIMED", "status": "completed", "tick": tick, "id": eid,
                "summary": f"🎁 Quest reward claimed: {qid}.",
                "summary_key": "feed.questRewardClaimed",
                "summary_params": {"quest": qid},
                "next_hint": "Continue with the next quest.",
                "next_hint_key": "feed.hint.questNext",
                "next_action": {"label_key": "report.action.next_quest", "tab": "village"},
            })
        elif t == "SCOUT_REPORT":
            tx, ty = p.get("to_x"), p.get("to_y")
            terr = str(p.get("terrain_type") or "unknown terrain")
            terr_code = str(p.get("terrain_type") or "unknown")
            occ = p.get("occupied_by")
            where = f"({tx},{ty})" if tx is not None and ty is not None else "target"
            occ_txt = f", occupied by {occ}" if occ else ", empty"
            scout_item: Dict[str, Any] = {
                "kind": "SCOUT_RESULT", "status": "completed", "tick": tick, "id": eid,
                "summary": f"🔭 Scout reached {where}: {terr}{occ_txt}.",
                "next_hint": ("Target is occupied — consider a raid." if occ else "Empty — try another target or expand."),
                "next_hint_key": "feed.hint.scoutOccupied" if occ else "feed.hint.scoutEmpty",
            }
            if tx is not None and ty is not None:
                scout_item["summary_key"] = "feed.scoutResult" if occ else "feed.scoutResultEmpty"
                sp_scout: Dict[str, Any] = {"x": int(tx), "y": int(ty), "terrain": terr_code}
                if occ:
                    sp_scout["occupant"] = str(occ)
                scout_item["summary_params"] = sp_scout
            scout_item["dungeon_rumor"] = (
                "🏚️ Scouts hear ruins nearby — after your first victory you unlock dungeon runs."
            )
            # Strategic intel (v647): the tile WAS scouted -> reveal a fog-safe defense estimate + plan.
            if villages is not None:
                intel = None
                try:
                    from game.mvp.scout_intel_v1 import build_scout_intel
                    defv = (villages.get(str(occ)) or {}) if (occ and isinstance(villages, dict)) else None
                    defender = {"troops": defv.get("troops")} if isinstance(defv, dict) and defv.get("troops") else None
                    intel = build_scout_intel(
                        tile={"x": tx, "y": ty, "terrain_type": terr, "occupied_by": occ,
                              "resources": p.get("resources") if isinstance(p.get("resources"), dict) else {}},
                        scouted=True, defender=defender, player_militia=int(player_militia or 0))
                except (ImportError, OSError, ValueError, TypeError, KeyError) as e:
                    _ = e
                if isinstance(intel, dict):
                    scout_item["intel"] = intel
                    rec = str(intel.get("recommended_action") or "")
                    tx_i, ty_i = int(tx or 0), int(ty or 0)
                    pm = int(player_militia or 0)
                    if rec == "raid" and occ and pm >= 2:
                        scout_item["next_action"] = {
                            "label_key": "report.action.raid_target",
                            "api": "/api/game/quick/raid",
                            "query": {},
                            "payload": {"x": tx_i, "y": ty_i, "militia": min(pm, max(2, pm))},
                            "enabled": True,
                        }
                    elif rec == "train_more" or pm < 2:
                        need = max(2, 3 - pm)
                        scout_item["next_action"] = {
                            "label_key": "report.action.train_more",
                            "label_params": {"n": need},
                            "api": "/api/game/quick/train",
                            "query": {"unit": "militia", "n": need},
                            "payload": {},
                            "enabled": True,
                        }
                    elif not occ:
                        scout_item["next_action"] = {
                            "label_key": "report.action.scout_adjacent",
                            "api": "/api/game/quick/scout",
                            "query": {},
                            "payload": {"x": tx_i + 1, "y": ty_i},
                            "enabled": True,
                        }
            if "next_action" not in scout_item:
                tx_i, ty_i = int(tx or 0), int(ty or 0)
                pm = int(player_militia or 0)
                if occ and pm >= 2:
                    scout_item["next_action"] = {
                        "label_key": "report.action.raid_target",
                        "api": "/api/game/quick/raid",
                        "query": {},
                        "payload": {"x": tx_i, "y": ty_i, "militia": min(pm, max(2, pm))},
                        "enabled": True,
                    }
                elif pm < 2:
                    need = max(2, 3 - pm)
                    scout_item["next_action"] = {
                        "label_key": "report.action.train_more",
                        "label_params": {"n": need},
                        "api": "/api/game/quick/train",
                        "query": {"unit": "militia", "n": need},
                        "payload": {},
                        "enabled": True,
                    }
            items.append(scout_item)
        elif t == "COMMAND_REJECTED":
            cmd = str(p.get("command_type") or "Action")
            why = str(p.get("human_hint") or _REJECT_EN.get(str(p.get("reason") or ""), str(p.get("reason") or "unknown reason")))
            items.append({
                "kind": "COMMAND_REJECTED", "status": "failed", "tick": tick, "id": eid,
                "summary": f"⛔ {cmd} rejected: {why}",
                "next_hint": "Fix the issue and try again.",
            })

    # Merge battle/dungeon results (already projected into reports_recent with winner/loot).
    for r in (reports_recent or []):
        if not isinstance(r, dict):
            continue
        kind = str(r.get("kind") or "")
        if kind not in ("battle", "dungeon"):
            continue
        # A battle belongs to the player as ATTACKER (own raid) OR as DEFENDER (e.g. NPC retaliation).
        is_own_raid = str(r.get("attacker_id") or "") in ("", pid)
        is_defender = str(r.get("defender_id") or "") == pid and str(r.get("attacker_id") or "") != pid
        if kind == "battle" and not (is_own_raid or is_defender):
            continue
        # C7.1/C7.2 (#6): defender-side battle (retaliation), DEFENDER POV, fully LOCALIZED via keys.
        if kind == "battle" and is_defender:
            rtick = int(r.get("resolve_tick") or r.get("tick") or 0)
            wl = str(r.get("winner") or "").lower()
            defender_won = wl.startswith("defender") or wl in ("defender_win", "loss")  # attacker "loss"
            dloss = r.get("defender_losses") if isinstance(r.get("defender_losses"), dict) else {}
            loot_lost = r.get("loot") if isinstance(r.get("loot"), dict) else {}
            losses_str = ", ".join(f"{int(v)} {k}" for k, v in sorted(dloss.items()) if int(v or 0)) or ""
            loot_str = ", ".join(f"{int(v)} {k}" for k, v in sorted(loot_lost.items()) if int(v or 0)) or ""
            title_key = "reports.retaliationVictory" if defender_won else "reports.retaliationDefeat"
            summary_key = "reports.retaliationRepelled" if defender_won else "reports.retaliationBrokeThrough"
            outcome = {
                "schema": "combat_outcome_v1", "verdict": "Victory" if defender_won else "Defeat",
                "title_key": title_key, "summary_key": summary_key,
                "units_lost": dict(dloss), "loot_gained": {}, "loot_lost": dict(loot_lost),
                "unlocks": [],
            }
            it_r: Dict[str, Any] = {
                "kind": "RETALIATION_RESULT", "status": "completed", "tick": rtick,
                "id": str(r.get("id") or r.get("event_id") or ""),
                "retaliation_id": str(r.get("event_id") or r.get("id") or ""),
                # Make the defense fight watchable: carry a resolvable replay ref so
                # the report opens THIS battle (not just "the latest one").
                "event_id": str(r.get("event_id") or r.get("id") or ""),
                "replay_id": str(r.get("replay_id") or ""),
                "title_key": title_key,
                "summary_key": summary_key,
                "summary_params": {"losses": losses_str, "loot": loot_str},
                # ASCII fallback only (UI must prefer the keys); no user-facing English hardcoding.
                "summary": ("Raiders repelled." if defender_won else "Raiders broke through."),
                "combat_outcome": outcome,
                "loss_key": "reports.retaliationLostUnits" if losses_str else None,
                "loot_key": "reports.retaliationLootStolen" if loot_str else None,
                "next_action": ({"label_key": "report.action.inspect_map", "tab": "map"} if defender_won
                                else {"label_key": "report.action.rebuild_army", "tab": "army"}),
            }
            items.append(it_r)
            continue
        tick = int(r.get("resolve_tick") or r.get("tick") or 0)
        winner = str(r.get("winner") or "")
        loot = r.get("loot_total")
        wl = winner.lower()
        won = bool(winner) and (winner == pid or wl.startswith("attacker") or wl in ("win", "attacker_win"))
        lost = wl.startswith("defender") or wl in ("loss", "defender_win")
        if kind == "battle":
            if won:
                verdict = "✅ victory"
            elif lost:
                verdict = "❌ defeat (defenders held)"
            elif winner:
                verdict = f"result: {winner}"
            else:
                verdict = "resolved"
            loot_txt = f", loot {int(loot)}" if isinstance(loot, int) and loot else ""
            losses = r.get("attacker_losses") if isinstance(r.get("attacker_losses"), dict) else {}
            survivors = r.get("survivors") if isinstance(r.get("survivors"), dict) else {}
            loss_txt = (", losses " + ", ".join(f"{v} {k}" for k, v in sorted(losses.items()))) if losses else ""
            surv_txt = (" · survived " + ", ".join(f"{v} {k}" for k, v in sorted(survivors.items()))) if survivors else ""
            summary = f"⚔️ Raid {verdict}{loot_txt}{loss_txt}.{surv_txt}"
            hint = "Try a stronger target with a bigger army." if won else "Train more units and try again (or a weaker target)."
            _tvid_early = str(r.get("to") or r.get("target_id") or "")
            _tv_early = villages.get(_tvid_early) if isinstance(villages, dict) else None
            _tx_early = _tv_early.get("x") if isinstance(_tv_early, dict) else None
            _ty_early = _tv_early.get("y") if isinstance(_tv_early, dict) else None
            _tname_early = _tv_early.get("name") if isinstance(_tv_early, dict) else None
            combat_outcome = _build_combat_outcome(
                r, pid=pid, won=won, lost=lost,
                target_x=int(_tx_early) if isinstance(_tx_early, (int, float)) else None,
                target_y=int(_ty_early) if isinstance(_ty_early, (int, float)) else None,
                target_name=str(_tname_early).strip() if _tname_early else None,
            )
        else:
            # CONTRACT universal standard 4 (nothing lies): the dungeon feed
            # line must reflect the actual outcome — "cleared" on a win only.
            room_txt = ""
            try:
                _room = int(r.get("dungeon_room") or 0)
                if _room > 0:
                    room_txt = f" (room {_room})"
            except (ValueError, TypeError):
                room_txt = ""
            if won:
                summary = f"🐉 Dungeon room cleared{room_txt} — see Reports."
                hint = "Push to the next room while your squad holds."
            elif lost:
                _al = r.get("attacker_losses") if isinstance(r.get("attacker_losses"), dict) else {}
                loss_txt = (" Losses: " + ", ".join(f"{v} {k}" for k, v in sorted(_al.items()))) if _al else ""
                summary = f"🐉 Dungeon raid repelled{room_txt}.{loss_txt} See Reports."
                hint = "Train more units and try again."
            else:
                summary = f"🐉 Dungeon raid resolved{room_txt} — see Reports."
                hint = "Check the report for the outcome."
            combat_outcome = None
        item: Dict[str, Any] = {
            "kind": "RAID_RESULT" if kind == "battle" else "DUNGEON_RESULT",
            "status": "completed", "tick": tick, "id": str(r.get("id") or r.get("event_id") or ""),
            "summary": summary, "next_hint": hint,
        }
        if item["kind"] == "DUNGEON_RESULT":
            # B1: relay the replay linkage so the client can open the dungeon replay (WIN or LOSS),
            # exactly like a raid resolves battle_<event_id>. Without this the DUNGEON_RESULT item
            # carried no event_id/replay_id, so the "watch replay" button never appeared.
            _eid = str(r.get("event_id") or r.get("id") or "").strip()
            if _eid:
                item["event_id"] = _eid
                item["replay_id"] = str(r.get("replay_id") or f"battle_{_eid}")
        # Same-target loop closers (UI audit #15): resolve the target village to
        # map coords so the report card can offer Raid again / Scout again /
        # Open target honestly. Read-time projection only.
        _tvid = str(r.get("to") or r.get("target_id") or "")
        _tv = villages.get(_tvid) if isinstance(villages, dict) else None
        if isinstance(_tv, dict):
            _tx, _ty = _tv.get("x"), _tv.get("y")
            if isinstance(_tx, (int, float)) and isinstance(_ty, (int, float)):
                item["target"] = {"village_id": _tvid, "x": int(_tx), "y": int(_ty)}
        if kind == "battle":
            if won:
                item["next_action"] = {"label_key": "report.action.scout_next", "tab": "map"}
            else:
                item["next_action"] = {
                    "label_key": "report.action.train_more",
                    "label_params": {"n": 3},
                    "api": "/api/game/quick/train",
                    "query": {"unit": "militia", "n": 3},
                    "payload": {},
                }
        if combat_outcome:
            item["combat_outcome"] = combat_outcome
        items.append(item)

    # Newest first; stable by (tick, id). Dedup by id.
    seen = set()
    out: List[Dict[str, Any]] = []
    for it in sorted(items, key=lambda x: (int(x.get("tick") or 0), str(x.get("id") or "")), reverse=True):
        key = str(it.get("id") or "") + "|" + str(it.get("kind") or "") + "|" + str(it.get("tick") or "")
        if key in seen:
            continue
        seen.add(key)
        out.append(it)
    return out[: max(1, int(limit))]
