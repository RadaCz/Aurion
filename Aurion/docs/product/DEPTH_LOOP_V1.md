# Depth Loop v1 — Evidence-Accurate Verdict (D1 + D1.1 + D1.2 + D1.2.1 + D1.3)

Two gates, two different claims. Do not conflate them:

- `tools/depth_loop_gate_v1.py` → **DEPTH_LOOP_AUTHORITY_PASS** — proves each
  subsystem's authority (expedition resolve/claim, gear mint/equip/salvage,
  exactly-once, Gear Law). It **injects troops and seeds a fixture squad item**;
  it is NOT a causal player loop.
- `tools/depth_loop_causal_gate_v1.py` → **DEPTH_LOOP_CAUSAL_PASS** — proves two
  causal loops with **production commands only** (no troop injection, no reward
  seeding; fixtures are the world_config/ux_config ops flags only). All numbers
  below are measured from gate evidence, not narrated.

## Intended onboarding loop (T1, primary — restored by D1.2)

```
REGISTER → HERO_CREATE → farm lvl1 → TRAIN militia
→ first canonical expedition (tutorial_keyrun) resolves
→ EXPEDITION_RESOLVED applied → expeditions_resolved = 1        (fixed in D1.2A)
→ onboarding step_first_expedition mints key/dungeon_t1 EXACTLY ONCE
→ tier-1 dungeon (seed-1 nearest: 6,0) under pve.require_dungeon_key
   – keyless raid: rejected, nothing consumed, no run
   – insufficient-troop raid: rejected, key AND run untouched   (fixed in D1.2C)
→ valid raids: key consumed exactly once, 3 room wins → CLEARED
→ first clear mints sword_uncommon (identity precomputed from
  gear_shard_seed_v1|1|6|0|p1 — matches actual mint)
→ EQUIP_GEAR projection → UNEQUIP → SALVAGE (rare_shard ×1, exactly once)
```

Measured cost to first gear (gate evidence `t1_cost_to_first_gear`):
**25 commands, 35 ticks, 1 expedition (3 choices)**; squad 55 free militia,
0 losses at tier 1. This is a plausible first session.

## Deeper loop (T3, secondary — depth evidence, not onboarding)

ruins_07 expeditions roll the `tier_2` key table (3000/10000 weight) — for
seed=1 and the gate's exact script the `key/dungeon_t3` mints on the run
recorded in evidence (`t3_expedition_reward_key.minted_at_run`; identical
across gate runs). The single tier-3 cave (-14,-21) consumes it exactly once;
first clear mints `helmet_epic` (precomputed identity match). The gate never
falls back to T3 to claim onboarding success — T1 checks fail the verdict on
their own.

## Fixed in D1.2 (commits `77943c1`, `24f3d77`)

1. **EXPEDITION_RESOLVED application restored** — removed from the feed
   passthrough tuple; the canonical CHOOSE emitter fired never (it checked
   `status=="RESOLVED"` while the handler returns `resolved: True`) and is
   fixed; the event handler now counts exactly once per expedition
   (`expeditions_meta.counted_resolved` identity guard), never at arrival,
   never on replay, and never writes/overwrites a report for canonical
   expeditions. Proven by `tests/test_expedition_resolved_applies_rewards_v1.py`.
2. **Dungeon key atomicity** — `validate_raid_squad()` (pure, single
   implementation) resolves the attacker village and validates every requested
   unit count BEFORE key consumption/run creation; malformed/negative/unknown
   counts are rejected; `DUNGEON_KEY_MISSING` became a clean
   `dungeon_key_required` rejection; every rejected raid emits one
   COMMAND_REJECTED event with a stable reason and no exception text (internal
   errors go to ops). One key cannot open two dungeons in the same tick and
   never goes negative. Proven by `tests/test_dungeon_key_atomicity_v1.py`.

## Fixed in D1.2.1 (commits `52a7b24`, `ea70930`)

3. **One expedition identity guard for ALL side effects** — dominance
   (`record_expedition_clear`) previously ran before the exactly-once guard,
   so a replayed EXPEDITION_RESOLVED event could duplicate dominance points.
   Per-player stats, the counted marker (bounded tail, keep-last 2000) and
   dominance now commit behind one guard, exactly once per canonical
   expedition_id; dominance stays explicitly optional (non-blocking on
   failure, never retried, so never duplicated). Proven by
   `tests/test_expedition_resolved_dominance_guard_v1.py`.
4. **GET /api/game/dungeon_run is read-only** — the route used the
   get-or-create function (could create a run, reset FAILED state, and consume
   a key from a read) and `read_status_summary` (rewrites items.json /
   villager_pools.json). The contract is split: `read_dungeon_run()` (pure
   lookup, read routes) vs `get_or_create_dungeon_run()` (called only from
   accepted DUNGEON_RAID execution). GET now returns
   `{run, world, dungeon, required_key, player_owns_key}` with byte-identical
   persistence, proven 10× in `tests/test_dungeon_run_get_readonly_v1.py`.
   Run creation belongs exclusively to DUNGEON_RAID.

## Fixed in D1.2.2 (commits `bd9fd06`, `a10c460`)

5. **Crash-recoverable expedition resolved receipts** — authority is
   `world.expedition_resolved_receipts` + stats in atomically replaced
   `world.json` only. The expedition record marker (`resolved_effects_applied`)
   is a repairable projection merged onto a fresh `expeditions.json` read after
   world commit. Contract:
   - orphan marker without receipt → replay may recover stats (exactly-once after commit);
   - receipt without marker → blocks double-count; marker repair only on the next
     encounter/replay/reconciliation for that `expedition_id` (not arbitrary save);
   - absent encounter, missing marker is cosmetic and does not affect authority.
   Proven by `tests/test_expedition_resolved_durable_idempotency_v1.py` and
   `tests/test_expedition_resolved_marker_staging_v1.py`.
6. **Private dungeon GET auth** — `_guard_private_player_read` on all private
   dungeon read aliases (session/TG/Origin contract). Proven by
   `tests/test_dungeon_run_get_auth_v1.py`.

### Receipt registry size debt (measured)

| receipts | canonical `world.json` size |
|----------|---------------------------|
| 10k      | ~290 KB                   |
| 100k     | ~2.9 MB                   |

Unbounded growth; future work: immutable receipt ledger or external index (no
compaction in D1.2.2).

## Midgame loop (T2 — D1.3)

Additive deterministic anchors (`poi_t2_bandit_anchor`, `poi_t2_shrine_anchor`)
place `bandit_camp_01` + `shrine_01` on empty midgame-ring tiles without moving
the random dungeon pool (T1 golden tiles unchanged). `tutorial_keyrun` keeps
`key/dungeon_t2`; causal gate proves tutorial grant → nearest T2 POI
(seed-1: `0,18` bandit_camp_01) → keyed raid → `sword_rare` first clear.
T1 onboarding cost unchanged: **25 commands / 35 ticks / 1 expedition**.

Pinned T2 coords (seeds 1 / 42 / 99):

| seed | bandit_camp_01 | shrine_01 | T3 anchor |
|------|----------------|-----------|-----------|
| 1 | 0, 18 | 11, 8 | -14, -21 |
| 42 | -18, 2 | -2, -18 | 21, -28 |
| 99 | -9, -4 | -1, -13 | 7, -25 |

Backward compat: `map_content_migrations_v1.tier2_bridge` stamp in
`world.json` (idempotent; triggered from `write_map_pois`, not GET).

## Fixed in D1.3

A. **Tier-2 bridge** — `game/world/map_poi_anchors_v1.py` overlay;
   `tests/test_tier2_dungeon_bridge_v1.py`; causal `t2_*` checks.
B. **Legendary/mythic templates** — six HERO_GEAR entries in `gear_v1.json`;
   `game_gear_drop_tables_proof` fails closed on positive-weight rarities
   without templates; seed-1 T3 still `helmet_epic`.

## Prior open defects (closed in D1.3)

~~A. Tier-2 gap~~ → fixed via additive anchors (tutorial key live).
~~B. Rarity gap~~ → legendary/mythic templates added (10% T3 no-drop removed).

(The former GET-mutation defect is fixed — see "Fixed in D1.2.1" above.)

## Gear Law flows (unchanged, proven)

- **HERO_GEAR:** dungeon clear / shard craft / market → `inventory.json`;
  equip `EQUIP_GEAR`/`UNEQUIP_GEAR` (status projection only — gear still feeds
  **no combat formula**; `battle_v1` equipment modifiers are hardcoded
  identity); salvage per Gear Law yield map, exactly-once by tx; craft
  `CRAFT_HERO_GEAR_FROM_SHARDS`.
- **SQUAD_GEAR:** blueprint craft → `EQUIP_VILLAGERS` → units (real combat
  effect); **salvage forbidden** (`gear_law_squad_salvage_forbidden`) — proven
  in the isolated fixture test `tests/test_salvage_inventory_json_squad_reject_v1.py`
  and the authority gate. Not part of the causal player path.

## Fixture inventory (what each proof uses)

| proof | fixtures used |
|---|---|
| causal gate (`depth_loop_causal_gate_v1`) | world_config + ux_config ops flags only |
| authority gate (`depth_loop_gate_v1`) | troop top-up into villages.json; seeded squad item for Gear Law reject |
| key atomicity tests | seeded items.json key + villages.json troops (existing fixture contracts) |
| squad salvage reject unit test | seeded squad item (existing fixture contract) |

## What is playable today (frontend wired)

Expedition loop (`expedition.js`), `DUNGEON_RAID` (`combat.js`), salvage/craft
suggestion chips. No gear UI, no key UI beyond count chips; `EQUIP_GEAR` has no
frontend caller.

## Recommendation after D1.2

1. D2 gear UI (equip/salvage panel on the army tab), with the
   gear→combat wiring decision made explicitly first.

## Known debt

`tests/TEST_MANIFEST.json` is stale for the committed depth tests
(test_depth_loop_golden_path_v1, test_depth_loop_causal_path_v1,
test_expedition_resolved_applies_rewards_v1, test_dungeon_key_atomicity_v1).
`tools/tests_manifest.py` scans the working tree (no index-aware mode), and
regenerating from this dirty tree would embed the owner's uncommitted
v708/mafia/fog tests. Regenerate in the owner's commit that lands those tests.
