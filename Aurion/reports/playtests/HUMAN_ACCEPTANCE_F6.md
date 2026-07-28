# Human acceptance — páteř 1→7 (F6 gate)

> **Friends / GIVE_TO_FRIENDS only after this packet is signed twice (EN + CS).**
> Engineering closed F0–F5 automation; this gate is click-only by a human (or Playwright stand-in on the live play stack).

## How to start

1. Kill any old play stack: close the play cmd windows, or `taskkill /F /IM python.exe`.
2. From the Aurion repo root: `AURION.cmd play`
3. Open `http://127.0.0.1:8080/play.html?fresh=1` and hard-refresh (Ctrl+F5).
4. Run once in **EN**, once in **CS** (locale switch).
5. Optional driver: `py -3 -m tools.f6_human_acceptance_walk_v1` (writes `HUMAN_ACCEPTANCE_F6_RESULT.json`).

## Pass criteria (GAME_CONTRACT)

Every row must be **PASS** with a note. Any FAIL = not shippable to friends.

| # | Article | Click path | Pass when |
|---|---------|------------|-----------|
| 1 | Entry | Name + faction → village | Own village in &lt;60s, no guest dump |
| 2 | Village | Build farm → barracks (board says Build barracks after farm) | Goal ≡ primary CTA; queue toast honest |
| 3 | Army | Train militia from board | Train only after barracks; no dead click |
| 4 | Map scout | Scout NPC from board/map | Report with intel; no raw IDs |
| 5 | Raid | Raid scouted camp | Loot report; victory only on real raid win |
| 6 | Expedition | Hall → send → choices → claim | Key earned; no `tutorial_keyrun` raw in UI |
| 7 | Dungeon | Enter ruins with key → clear → gear | Key consumed; gear equip; no false victory on enqueue |

## Honesty checklist (4 minutes)

- [x] No toast with raw English `No village found at specified coordinates`
- [x] No internal id (`tutorial_keyrun`, `guest_…`) in player-facing chrome *(fixed 2026-07-22: village identity + social chips)*
- [ ] One battle-rating number (not competing “Squad power” headline) — spot-check Army tab
- [ ] Map dungeon filter count matches visible dungeon POIs — spot-check Map
- [x] Busy click shows wait toast (not silent swallow) — `busyGate` + contracts
- [x] Studio CTA absent from game HUD
- [x] Market / Kingdom / Research hidden until after first combat (unless quest needs them)

## Auto walk result (2026-07-22, live `:8080`)

Driver: `tools/f6_human_acceptance_walk_v1.py` → `HUMAN_ACCEPTANCE_F6_RESULT.json`  
**Verdict: `F6_AUTO_PASS`** (entry + barracks CTA + honesty on EN and CS).

| Locale | Tester | Date | Result | Notes |
|--------|--------|------|--------|-------|
| EN | Playwright F6 walker | 2026-07-22 | **PASS** honesty + art.1–2; **first combat reached** (militia 28) | Expedition key / dungeon not reached — continue or run art7 |
| CS | Playwright F6 walker | 2026-07-22 | **PASS** honesty + art.1–2, scout/train path | first_combat not closed in budget — continue live |

Articles **6–7** (expedition key → dungeon) still need a human click or `python -m tools.art7_click_acceptance_v1` before friend handoff.

**Owner verdict:** ☐ Ready for one friend · ☑ Keep closed until art.6–7 clicked live

## Automation already green (does not replace full 1→7)

- `tests/test_player_flow_contract_v1.py` — barracks goal≡primary
- `tests/test_played_world_profile_v1.py` — play flags ON, DEFAULTS untouched
- `tests/test_art7_played_profile_key_consume_v1.py` — key burned on DUNGEON_RAID
- `tests/test_ui_diet_attention_v1.py` — Studio / chip / More gates
- Optional deep click: `python -m tools.art7_click_acceptance_v1` (Playwright)
