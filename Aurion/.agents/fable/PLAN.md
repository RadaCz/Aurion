# PLAN — D3 SQUAD GEAR VERTICAL SLICE (active)

Baseline: e194424 + D2 worktree (green per checkpoint). No commits until approval.

| phase | status |
|-------|--------|
| A discovery -> .agents/fable/D3_DISCOVERY.md | done |
| B squad_gear_projection_v1 + authority tests (10) | active |
| C squad_combat_v1 shared truth + battle_v1 delegation + report squad block + parity tests | active |
| D Army UI squad workshop (delegated handlers, i18n en/cs, 3 viewports) | pending |
| E tools/d3_squad_gear_gate_v1.py + vertical-slice test | pending |
| F browser gate reports/d3_squad_gear/ (3 viewports) | pending |
| G focused suites + D1/D2 gates re-run | pending |
| H independent diff review; fix P0/P1 | pending |

Constraints: no unit_weapon revival, no unequip command, salvage stays forbidden,
no villager decrement change, dungeon-only combat path, index-aware staging only,
NOT COMMITTED until user approves.

# PLAN — D2 HERO GEAR PLAYER LOOP (active)

Baseline: **e194424**. Mission: full visible gear loop
(dungeon drop → Army UI → compare → equip → stronger dungeon battle →
report line → unequip parity → salvage once → shards → craft once → equip).

## Architecture (DECISIONS.md D2)

- **Canonical HERO_GEAR authority:** `inventory.json` items + `equipped_by_player`
  via `hero_gear_state_v1.py`
- **Legacy alpha:** `heroes.json` hero.inventory + HERO_EQUIP_ITEM — adapter only,
  not production salvage/combat/UI truth
- **Shards/receipts:** `heroes.json` hero.rarity_shards + tx maps (`salvage_results`,
  `shard_recipe_results`) — economic ledger, not gear storage
- **Combat:** `hero_gear_combat_v1.py` → dungeon `player_damage_multiplier` (int milli)
- **Projection:** `hero_gear_projection_v1.py` — client must not derive rules

## Steps

| step | status | notes |
|------|--------|-------|
| S1 equip authority + migration + readers | **done** | tests in `test_hero_gear_authority_v1.py` |
| S2 combat hook + report + parity tests | **partial** | need cap, fail-closed affix, byte replay |
| S3 single salvage authority + crash recovery | **active** | reverse search order; pending/receipt pattern |
| S4 projection completeness + player scope | **active** | salvage yield, rng_stats, labels |
| S5 UI safe DOM + confirm + i18n + polish | **active** | remove onclick injection |
| S6 browser gate 3 viewports + interaction matrix | **pending** | extend `d2_gear_browser_gate_v1.py` |
| S7 backend test matrix (XSS, dual-store, crash, combat) | **active** | |
| S8 fresh-context reviewer; P0/P1 loop | **pending** | |
| S9 filtered commits | **blocked** | wait for done bar |

## Next actions (ordered)

1. ~~gear_panel XSS~~ ✓
2. ~~SALVAGE inventory-first~~ ✓
3. craft crash recovery (`craft_pending`)
4. combat matrix + byte replay parity tests
5. projection player-scope test
6. browser gate 3 VP + interaction matrix
7. fresh-context reviewer

## Dirty files (stage D2 hunks only)

`tick_runner.py`, `status_cli.py`, `dungeon_raid.py`, `service.py`, `army.js`,
`combat.js`, `gear_panel.js`, `en.js`, `cs.js`, `index.html`, `play.html`
