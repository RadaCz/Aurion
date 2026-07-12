from __future__ import annotations

import json
from typing import Any, Dict, List, Tuple

# Anti-inflation upkeep ratchet bound (owner-approved 2026-07-12): the rate
# previously grew +1 per spike with no cap and no decrease path, and NPC
# hoarding kept the spike condition permanently true — every world
# food-starved within minutes (rate observed at 67 live).
UPKEEP_RATE_CAP = 5


def _default_state(tick: int = 0) -> Dict[str, Any]:
    return {
        "schema": "economy_state_v1",
        "schema_version": 1,
        "tick": int(tick),
        "tax_rates": {"storage_tax_milli": 0},
        "caps": {"max_offers_per_player": 10, "max_daily_accepts": 50, "storage_cap_mult_milli": 1000},
        "fees": {"market_listing_fee": {}, "market_accept_fee": {}, "dungeon_entry_fee": {"food": 1}, "repair_heal_fee": {}},
        "upkeep_rates": {"food_per_10_troops": 0},
        "alerts": [],
        "last_adjust_tick": int(tick),
    }


def _metrics(*, villages: Dict[str, Any], market: Dict[str, Any], ledger: Dict[str, Any], tick: int) -> Dict[str, Any]:
    supply = {"wood": 0, "clay": 0, "iron": 0, "food": 0, "gold": 0}
    active_players = set()
    vmap = villages.get("villages") if isinstance(villages, dict) else {}
    if isinstance(vmap, dict):
        for v in vmap.values():
            if not isinstance(v, dict):
                continue
            owner = str(v.get("owner_id") or "")
            if owner:
                active_players.add(owner)
            res = v.get("resources") if isinstance(v.get("resources"), dict) else {}
            for k in supply.keys():
                try:
                    supply[k] += int(res.get(k, 0) or 0)
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                    raise AssertionError("ECONOMY_GOVERNOR_SUPPLY_PARSE_FAILED") from e

    market_volume = int((market.get("metrics") or {}).get("volume", 0) or 0)
    wallet_supply = int((ledger.get("wallet_supply") or 0) if isinstance(ledger, dict) else 0)
    shards_supply = int((ledger.get("shards_supply") or 0) if isinstance(ledger, dict) else 0)
    return {
        "schema": "economy_metrics_v1",
        "schema_version": 1,
        "tick": int(tick),
        "supply": supply,
        "market_volume": int(market_volume),
        "wallet_supply": int(wallet_supply),
        "shards_supply": int(shards_supply),
        "active_players": int(len(active_players)),
    }


def govern(
    world: Dict[str, Any],
    villages: Dict[str, Any],
    market: Dict[str, Any],
    ledger: Dict[str, Any],
    tick: int,
    ruleset: Dict[str, Any],
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Pure economy governor. Returns (mutations, report) with no IO."""
    state = ruleset.get("economy_state") if isinstance(ruleset, dict) else None
    if not isinstance(state, dict):
        state = _default_state(tick=int(tick))

    metrics = _metrics(villages=villages, market=market, ledger=ledger, tick=int(tick))
    mutations: Dict[str, Any] = {"economy_state": dict(state), "village_resource_set": [], "hero_shards_set": [], "ledger_entries": [], "alerts": []}

    # Ruleset overrides (DAO PATCH_RULESET): if a tax knob is explicitly set, keep it fixed.
    locked_storage_tax_milli = None
    params_rs = ruleset.get("params") if isinstance(ruleset, dict) else None
    taxes_rs = params_rs.get("taxes") if isinstance(params_rs, dict) else None
    if isinstance(taxes_rs, dict) and "storage_tax_milli" in taxes_rs:
        raw_val = taxes_rs.get("storage_tax_milli")
        sval = str(raw_val).strip() if raw_val is not None else ""
        is_int = sval.isdigit() or (sval.startswith("-") and sval[1:].isdigit())
        if is_int:
            locked_storage_tax_milli = int(sval)
            st = mutations.get("economy_state")
            if isinstance(st, dict):
                tr = st.get("tax_rates")
                if not isinstance(tr, dict):
                    tr = {}
                    st["tax_rates"] = tr
                tr["storage_tax_milli"] = int(locked_storage_tax_milli)
                mutations["economy_state"] = st

    # Storage caps + spoilage (deterministic)
    params = (world.get("params") or {}) if isinstance(world, dict) else {}
    base_cap = int(params.get("resource_cap", 500) or 500)
    cap_mult_milli = int((state.get("caps") or {}).get("storage_cap_mult_milli", 1000) or 1000)
    vmap = villages.get("villages") if isinstance(villages, dict) else {}
    storage_tax_milli = int(((mutations.get("economy_state") or state).get("tax_rates") or {}).get("storage_tax_milli", 0) or 0)
    hoarding_hits = 0
    if isinstance(vmap, dict):
        for vid, v in vmap.items():
            if not isinstance(v, dict):
                continue
            b = v.get("buildings") if isinstance(v.get("buildings"), dict) else {}
            wh = int(b.get("warehouse", 0) or 0)
            gran = int(b.get("granary", 0) or 0)
            bonus = int(v.get("storage_bonus", 0) or 0)
            cap = int((base_cap + wh * 200 + bonus) * int(cap_mult_milli) // 1000)
            # Granary raises the FOOD cap only, +500/level (Village Depth Wave
            # 1, owner-approved 2026-07-12; mirrors tick_runner._village_food_cap).
            # Without this, spoilage would silently erase every tick the food
            # headroom the granary building is supposed to grant.
            food_cap = int(cap + gran * 500)
            res = v.get("resources") if isinstance(v.get("resources"), dict) else {}
            total_res = 0
            for rk in ("wood", "clay", "iron", "food"):
                rk_cap = food_cap if rk == "food" else cap
                try:
                    val = int(res.get(rk, 0) or 0)
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                    val = 0
                total_res += max(0, int(val))
                if val > rk_cap:
                    mutations["village_resource_set"].append({"village_id": str(vid), "resource": rk, "value": int(rk_cap)})
                    mutations["ledger_entries"].append({
                        "tx_id": f"economy|spoilage|{tick}|{vid}|{rk}",
                        "tick": int(tick),
                        "reason": "spoilage",
                        "amount": {rk: int(val - rk_cap)},
                        "from": str(v.get("owner_id") or ""),
                        "to": "sink",
                        "category": "spoilage",
                        "proof_hash": None,
                    })
            # Hoarding/storage tax (deterministic, integer math). Threshold is
            # half the 4-resource max (wood+clay+iron+food) -- with no granary
            # this is exactly cap*2 (unchanged); a granary raises the food
            # share of that max so a granary village isn't falsely flagged as
            # hoarding for legitimately holding more food.
            hoarding_threshold = int(3 * cap + food_cap) // 2
            if total_res > hoarding_threshold:
                hoarding_hits += 1
            if storage_tax_milli > 0 and total_res > hoarding_threshold:
                for rk in ("wood", "clay", "iron", "food"):
                    try:
                        val = int(res.get(rk, 0) or 0)
                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                        val = 0
                    tax = int(max(0, val) * int(storage_tax_milli) // 1000)
                    if tax > 0:
                        mutations["village_resource_set"].append({"village_id": str(vid), "resource": rk, "delta": -int(tax)})
                        mutations["ledger_entries"].append({
                            "tx_id": f"economy|storage_tax|{tick}|{vid}|{rk}",
                            "tick": int(tick),
                            "reason": "storage_tax",
                            "amount": {rk: int(tax)},
                            "from": str(v.get("owner_id") or ""),
                            "to": "sink",
                            "category": "tax",
                            "proof_hash": None,
                        })
    # Shards caps (per-hero). v295+: split namespaces (tier_shards vs rarity_shards).
    # Back-compat: legacy heroes may still store tier shards under key "shards".
    heroes = ledger.get("heroes") if isinstance(ledger, dict) else None
    if isinstance(heroes, list):
        for h in heroes:
            if not isinstance(h, dict):
                continue
            tier_shards = h.get("tier_shards") if isinstance(h.get("tier_shards"), dict) else {}
            legacy_shards = h.get("shards") if isinstance(h.get("shards"), dict) else {}
            # Prefer explicit tier_shards; otherwise treat legacy shards as tier shards for capping.
            tier_src = tier_shards if isinstance(tier_shards, dict) and tier_shards else legacy_shards
            rarity_shards = h.get("rarity_shards") if isinstance(h.get("rarity_shards"), dict) else {}

            def _cap_map(m: dict, *, per_token_cap: int, total_cap: int) -> dict:
                total = 0
                new_map: dict = {}
                for sk in sorted(m.keys()):
                    sv = m.get(sk)
                    try:
                        val = int(sv or 0)
                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                        val = 0
                    if val > int(per_token_cap):
                        val = int(per_token_cap)
                    new_map[str(sk)] = int(val)
                    total += max(0, val)
                if total > int(total_cap):
                    over = total - int(total_cap)
                    for kk in sorted(new_map.keys()):
                        if over <= 0:
                            break
                        take = min(over, int(new_map.get(kk) or 0))
                        new_map[kk] = int(new_map.get(kk) or 0) - int(take)
                        over -= int(take)
                return new_map

            new_tier = _cap_map(tier_src, per_token_cap=2000, total_cap=5000)
            new_rarity = _cap_map(rarity_shards, per_token_cap=2000, total_cap=5000)

            old_tier_norm = {str(k): int(tier_src.get(k) or 0) for k in sorted(tier_src.keys())}
            old_rarity_norm = {str(k): int(rarity_shards.get(k) or 0) for k in sorted(rarity_shards.keys())}
            if new_tier != old_tier_norm or new_rarity != old_rarity_norm:
                # Include both new tier_shards and legacy alias "shards" so older tooling/tests can inspect it.
                mutations["hero_shards_set"].append(
                    {
                        "hero_id": str(h.get("hero_id") or ""),
                        "tier_shards": new_tier,
                        "rarity_shards": new_rarity,
                        "shards": new_tier,
                    }
                )

    # Unit upkeep (food drain)
    upkeep = state.get("upkeep_rates") if isinstance(state.get("upkeep_rates"), dict) else {}
    rate = int(upkeep.get("food_per_10_troops", 1) or 0)
    rs_params = ruleset.get("params") if isinstance(ruleset.get("params"), dict) else {}
    taxes_patch = rs_params.get("taxes") if isinstance(rs_params.get("taxes"), dict) else {}
    if taxes_patch:
        new_state = dict(state)
        new_state["tax_rates"] = dict(taxes_patch)
        mutations["economy_state"] = new_state
    rate += int((rs_params or {}).get("upkeep_rate_bonus", 0) or 0)
    if rate > 0 and isinstance(vmap, dict):
        for vid, v in vmap.items():
            if not isinstance(v, dict):
                continue
            troops = v.get("troops") if isinstance(v.get("troops"), dict) else {}
            total = 0
            for tv in troops.values():
                try:
                    total += int(tv or 0)
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                    raise AssertionError("ECONOMY_GOVERNOR_TOTAL_PARSE_FAILED") from e
            if total <= 0:
                continue
            upkeep_food = (int(total) * int(rate) + 9) // 10
            cur_food = 0
            res = v.get("resources") if isinstance(v.get("resources"), dict) else {}
            try:
                cur_food = int(res.get("food", 0) or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                cur_food = 0
            if upkeep_food > cur_food:
                upkeep_food = int(cur_food)
            if upkeep_food > 0:
                mutations["village_resource_set"].append({
                    "village_id": str(vid),
                    "resource": "food",
                    "delta": -int(upkeep_food),
                })
                mutations["ledger_entries"].append({
                    "tx_id": f"economy|upkeep|{tick}|{vid}",
                    "tick": int(tick),
                    "reason": "unit_upkeep",
                    "amount": {"food": int(upkeep_food)},
                    "from": str(v.get("owner_id") or ""),
                    "to": "sink",
                    "category": "upkeep",
                    "proof_hash": None,
                })

    # Anti-inflation: if PLAYER supply spikes, increase upkeep rate — bounded,
    # symmetric, and player-driven (owner-approved 2026-07-12). NPC villages
    # hoard at cap by design; counting them made the spike condition
    # permanently true and the unbounded +1 ratchet starved every world.
    player_supply = 0
    player_village_count = 0
    if isinstance(vmap, dict):
        for v in vmap.values():
            if not isinstance(v, dict):
                continue
            owner = str(v.get("owner_id") or "")
            if not owner or owner.startswith("npc_"):
                continue
            player_village_count += 1
            res = v.get("resources") if isinstance(v.get("resources"), dict) else {}
            for k in ("wood", "clay", "iron", "food"):
                try:
                    amount = int(res.get(k, 0) or 0)
                except (ValueError, TypeError):
                    amount = 0  # non-numeric resource value counts as zero supply
                player_supply += amount
    target = int(base_cap) * max(1, int(player_village_count)) * 2
    cur_rate = int(upkeep.get("food_per_10_troops", 1) or 1)
    if target > 0 and player_supply > target and cur_rate < UPKEEP_RATE_CAP:
        new_state = dict(state)
        new_upkeep = dict(upkeep)
        new_upkeep["food_per_10_troops"] = min(int(UPKEEP_RATE_CAP), cur_rate + 1)
        new_state["upkeep_rates"] = new_upkeep
        new_state["last_adjust_tick"] = int(tick)
        new_state["alerts"] = list(state.get("alerts") or []) + [{"tick": int(tick), "type": "supply_spike"}]
        mutations["economy_state"] = new_state
        mutations["alerts"].append({"type": "supply_spike", "tick": int(tick)})
    elif target > 0 and player_supply <= target and cur_rate > 1:
        # Symmetric decay: supply normalized -> ease the drain back (floor 1,
        # the sink itself stays).
        new_state = dict(state)
        new_upkeep = dict(upkeep)
        new_upkeep["food_per_10_troops"] = cur_rate - 1
        new_state["upkeep_rates"] = new_upkeep
        new_state["last_adjust_tick"] = int(tick)
        mutations["economy_state"] = new_state
    # Hoarding -> bump storage tax rate (bounded)
    if hoarding_hits > 0 and locked_storage_tax_milli is None:
        new_state = dict(mutations.get("economy_state") or state)
        tr = dict(new_state.get("tax_rates") or {})
        tr["storage_tax_milli"] = min(200, int(tr.get("storage_tax_milli", 0) or 0) + 5)
        new_state["tax_rates"] = tr
        new_state["last_adjust_tick"] = int(tick)
        new_state["alerts"] = list(new_state.get("alerts") or []) + [{"tick": int(tick), "type": "hoarding"}]
        mutations["economy_state"] = new_state
        mutations["alerts"].append({"type": "hoarding", "tick": int(tick)})

    # Market caps (offers per player)
    offers = market.get("offers") if isinstance(market, dict) else {}
    max_offers = int((state.get("caps") or {}).get("max_offers_per_player", 10) or 10)
    if isinstance(offers, dict) and max_offers > 0:
        per_player: Dict[str, int] = {}
        for off in offers.values():
            if not isinstance(off, dict) or off.get("status") != "OPEN":
                continue
            pid = str(off.get("creator_id") or "")
            per_player[pid] = int(per_player.get(pid, 0)) + 1
        for pid, cnt in per_player.items():
            if int(cnt) > int(max_offers):
                mutations["alerts"].append({"type": "market_offer_cap", "player_id": pid, "count": int(cnt), "cap": int(max_offers)})
                st = mutations.get("economy_state")
                if isinstance(st, dict):
                    fees = st.get("fees") if isinstance(st.get("fees"), dict) else {}
                    lf = fees.get("market_listing_fee") if isinstance(fees.get("market_listing_fee"), dict) else {}
                    lf["wood"] = int(lf.get("wood", 0) or 0) + 1
                    fees["market_listing_fee"] = lf
                    st["fees"] = fees
                    mutations["economy_state"] = st

    report = {
        "schema": "economy_report_v1",
        "tick": int(tick),
        "metrics": metrics,
        "mutations": mutations,
        "reason": mutations.get("alerts") or [],
    }
    return mutations, report
