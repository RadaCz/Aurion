# VS1 Tutorial (Vertical Slice 1.0)

This tutorial is an **ops-layer, read-only** onboarding guide for the first session.

It does **not** write to truth and it does **not** mutate game state.
It only derives the next recommended step deterministically from:

- `read_status_summary(...)` (village, buildings, troops)
- report presence for the player (`list_reports_for_player`)
- hero inventory and shards

## Endpoint

- `GET /api/game/tutorial?player_id=<player_id>` (or without `player_id` in Telegram verified initData mode)

Response:

- `schema`: `tutorial_v1`
- `profile`: `vs1` when vertical slice is enabled and a profile is set
- `step`: next step (`key`, `title`, `text`, `next_tab`)
- `progress`: `done` / `total`

## Steps

The VS1 tutorial steps are:

1. `register`
   - Condition: player has no village (`village_id` missing)
   - Goal: finish registration and spawn
   - UI: Village Home

2. `build_farm`
   - Condition: `farm` building level is 0
   - Goal: build Farm level 1
   - UI: Village Home / Command Builder

3. `train_units`
   - Condition: militia count is less than 3
   - Goal: train at least 3 militia
   - UI: Village Home / Command Builder

4. `attack_npc`
   - Condition: player has no reports
   - Goal: perform one NPC attack and open the report / replay
   - UI: Village Home / Reports

5. `salvage`
   - Condition: hero has `shards.total == 0`
   - Goal: salvage one loot item into shards
   - UI: Hero

6. `craft`
   - Condition: hero has no equipment item in inventory
   - Goal: craft one gear item (Forge)
   - UI: Hero (Forge)

7. `complete`
   - Condition: player has crafted at least one equipment item
   - Goal: onboarding complete

## Notes

- The tutorial is designed for **Vertical Slice 1.0**. Advanced systems remain available in the engine but can be hidden with feature gates.
- The tutorial is intentionally conservative: it does not try to infer exact "NPC attack" content type, only the presence of at least one report.
