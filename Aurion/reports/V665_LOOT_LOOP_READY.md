# V665 — Loot Loop Ready Evidence

**Date:** 2026-06-25  
**Verdict:** LOOT_LOOP_READY  
**Build:** v665-open-alpha-candidate

## Scope (Phase E)

Salvage + craft hooks close the third player loop after dungeon loot:

- `game/mvp/salvage_suggestion_v1.py` — read + demo seed
- `game/mvp/craft_suggestion_v1.py` — shard recipe suggestion
- `player_flow_v1` — one-click salvage/craft + economy unblock NPC trade
- `quick_actions_route.py` — `/api/game/quick/salvage_suggested`, `/api/game/quick/craft_shard_suggested`
- `status_cli` — surfaces `salvage_suggestion`, `craft_suggestion`

## Automated gates

| Gate | Result |
|------|--------|
| forbidden patterns | PASS |
| test_first_loot_salvage_flow_v1 | PASS |
| test_player_flow_second_loop_v1 | PASS |
| deep_progression_autoplayer_v1 (200 steps) | PASS |
| play_html_golden_loop_v1 | PASS |

## Metrics (deep progression autoplayer)

See `reports/deep_progression_autoplay/deep_progression_report.json`.

## Known limitations

- Demo salvage item is an alpha hook (not drop-table driven).
- Human playtest (Phase B) still pending.

## Next

- Phase F: GDD gap matrix refresh + hero/squad binding visibility tests
- Phase G: further route extraction from service.py monolith
