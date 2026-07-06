# Route Inventory — Aurion 598
**Generated:** 2026-06-10  
**Source:** `clients/game_api/service.py` (14 215 ř.)  
**Method:** static regex scan `if path == "/api/..."` branches

## Souhrn

| Metrika | Hodnota |
|---------|---------|
| Celkem path-branches | 159 |
| Unikátní cesty | 148 |
| Duplicitní cesty | **11** (v 6 skupinách) |
| GET-side (`do_GET`) | ~115 |
| POST-side (`do_POST`) | ~44 |

## Duplicitní cesty (nutno sloučit)

| Path | Výskyt 1 | Výskyt 2 | Akce |
|------|--------:|--------:|------|
| `/api/game/ops/status` | L 4251 | L 5196 | sloučit |
| `/api/game/activity` | L 4116 | L 5273 | sloučit |
| `/api/dao/proposals` | L 4452 (stub `[]`) | L 11 439 (real) | smazat stub |
| `/api/game/village` | L 6111 | L 11 398 | sloučit |
| `/api/game/season` | L 5285 | L 6054 | sloučit |
| `/api/game/dev_balance` | L 8408 | ? | sloučit |
| `/api/game/dev_balance_profile` | L 8433 | ? | sloučit |
| `/api/game/doctor` | ? | ? | sloučit |
| `/api/game/ui/ping` | L 6237 | ? | sloučit |
| `/api/game/weekly/claim` | L 6356 | ? | sloučit |

## Kompletní seznam (GET-side)

```
/api/status                      L  3969
/api/game/state                  L  3971
/api/reports                     L  3974
/api/game/meta/hud               L  3997
/api/game/export                 L  4008
/api/game/onboarding/state       L  4050
/api/game/activity               L  4116  ← DUP
/api/game/ops/key_audit          L  4120
/api/game/ops/key_economy        L  4141
/api/game/alliance_wars          L  4164
/api/game/ops/status             L  4251  ← DUP
/api/game/territory              L  4307
/api/game/threat                 L  4350
/api/game/metrics                L  4434
/api/dao/proposals               L  4452  ← DUP (stub)
/api/game/spawn/options          L  4468
/api/health                      L  4488
/api/game/ops/summary            L  4523
/api/game/sessions               L  4980
/api/game/alliances              L  4999
/api/game/market/offers          L  5040
/api/game/market/locks           L  5066
/api/game/trade_journal/health   L  5092
/api/wallet/balance              L  5131
/api/game/metrics/daily          L  5144
/api/game/activity/health        L  5169
/api/game/ops/status             L  5196  ← DUP
/api/game/activity               L  5273  ← DUP
/api/game/season                 L  5285  ← DUP
/api/game/health                 L  5357
/api/game/errors                 L  5439
/api/game/season_end_report      L  5454
/api/game/season/end_state       L  5475
/api/game/season/scores          L  5487
/api/game/season/archive/list    L  5499
/api/game/season/claim           L  5533
/api/game/support_bundle         L  5581
/api/game/tick_summary           L  5607
/api/game/village_at             L  5614
/api/game/villages               L  5660
/api/game/world_map              L  5692
/api/game/catalog                L  5869
/api/game/crafting               L  5907
/api/game/shop/catalog           L  5919
/api/game/command_result         L  5926
/api/game/workdir_check          L  5942
/api/game/leaderboard            L  5956
/api/game/season                 L  6054  ← DUP
/api/game/season/status          L  6065
/api/game/proposals              L  6104
/api/game/village                L  6111  ← DUP
/api/game/quests/claim           L  6172
/api/game/quests                 L  6207
/api/game/ui/ping                L  6237  ← DUP
/api/game/daily                  L  6283
/api/game/daily/claim            L  6305
/api/game/weekly                 L  6336
/api/game/weekly/claim           L  6356  ← DUP
/api/game/demo/new_player_60s    L  6392
/api/game/progression_guard      L  6590
/api/game/season/objectives      L  6612
/api/game/reports/explain        L  6628
/api/game/status                 L  6667
/api/game/tutorial               L  6702
/api/game/factions               L  6825
/api/game/research/effects       L  6835
/api/game/research               L  6864
/api/game/spells                 L  6879
/api/game/hero                   L  6939
/api/game/mafia                  L  7003
/api/game/squads                 L  7036
/api/game/inventory              L  7063
/api/game/expedition_templates   L  7092
/api/game/dungeon_templates      L  7116
/api/game/season_quests          L  7132
/api/game/season/content         L  7149
/api/game/dungeons               L  7192
/api/game/expeditions/dd_state   L  7244
/api/game/dungeon_run            L  7255
/api/game/dungeons/state         L  7287
/api/game/dungeons/navigator     L  7432
/api/game/dungeons/recent        L  7580
/api/game/expeditions            L  7772
/api/game/belief/summary         L  7926
/api/game/reports                L  7975
/api/game/reports/recent         L  8001
/api/game/events                 L  8133
/api/game/inbox                  L  8197
/api/game/replay                 L  8346
/api/game/dev_balance            L  8408  ← DUP
/api/game/dev_balance_profile    L  8433  ← DUP
/api/game/dev_balance_export     L  8459
/api/game/demo_new_player        L  8491
/api/game/alliance/create        L  8654
/api/game/alliance/join          L  8684
/api/game/market/create_offer    L  8714
/api/game/market/list_offers     L  8745
/api/game/market/accept_offer    L  8772
/api/game/dev_seed_demo          L  8823
/api/game/report                 L  8843
/api/game/build_cost             L  8870
/api/game/build_preview          L  8890
/api/game/dao/proposals          L  8910
/api/game/dao/effective_params   L  8956
/api/game/dao/enactments         L  8971
/api/game/pve/cadence            L  8989
/api/game/ops/metrics            L  9010
/api/game/profile                L  9026
/api/game/me                     L  9112
/api/game/map                    L  9126
/api/ops/support_bundle/download L  9198
/api/ops/events_since            L  9241
/api/ops/outbox_since            L  9292
/api/game/village/state          L  9376
/api/game/map/tile_explain       L  9431
/api/game/regions                L 11356
/api/game/regions/player         L 11378
/api/game/village                L 11398  ← DUP
/api/dao/proposals               L 11439  ← DUP (real)
```
