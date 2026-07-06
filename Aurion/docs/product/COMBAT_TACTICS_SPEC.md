# Combat & Tactics — Repo Archaeology (2026-06-28)

> **North star:** [VERTICAL_SLICE_1_0.md](../VERTICAL_SLICE_1_0.md) — choose tactics, watch replays, PvE progression.

## Core fantasy (authoritative)

Build a village, train a small force, **choose tactics**, **watch combat replays**, earn progression from PvE.

---

## What EXISTS (backend + legacy UI)

| Layer | Location | Status |
|-------|----------|--------|
| **Tactics catalog SSOT** | `game/content/battle/tactics_v1.json` | 10+ tactics, phase mods (approach/clash/morale), attack/defense tags, defaults |
| **Resolver** | `game/mvp/battle_v1.py`, `tick_runner.py` ATTACK handler | Turn-phased resolution; `attacker_tactic` / defender default from `players.json` |
| **Commands** | `SET_DEFAULT_DEFENSE_TACTIC`, `ATTACK` | Payload: `attacker_tactic`, `troops`, `from_village_id`, `to_village_id` ([command_inventory_598.md](../command_inventory_598.md)) |
| **Battle reports** | `battle_report_v1` in `reports/battle_*.json` | Includes `attacker_tactic_used`, `defender_tactic_used`, `tactic_effect_breakdown`, `replay_ref` |
| **Replay storage** | `workdir/replays/battle_{event_id}.json` | Raw replay with `phases[]`, each phase has `events[]` |
| **Replay API** | `GET /api/game/replay/{id}` → `build_replay_view_v1()` | Returns `replay_view_v1`: `frames`, `summary`, `highlights`, tactic used |
| **Tactics on status projection** | `build_village_panel_section_next_action_v1`, tile_explain `next_action` | `tactics_presets`, `default_tactics`, `tactic_preview_effects` |
| **Defense setter API** | `POST /api/game/player/set_default_defense_tactic` | Queues `SET_DEFAULT_DEFENSE_TACTIC` |
| **Tile explain (gated)** | `GET /api/game/map/tile_explain` + `AURION_UI_COMBAT_TACTICS=1` | `combat_tactics` block with defender variants |
| **Action card variants** | tile_explain action_cards + `AURION_UI_ACTION_CARDS=1` | ATTACK CTAs with per-tactic `attacker_tactic` in payload_b64 |
| **Legacy web_ui** | `clients/game_api/web_ui/ui/modules/ui_map.js`, `ui_village.js` | Tactic picker + defense setter (NOT canonical) |
| **Tests** | `test_battle_v1_*`, `test_replay_payload_*`, `test_tile_explain_action_cards_tactic_variants_v1` | Backend contracts green |

### ATTACK payload (UI must send)

```json
{
  "from_village_id": "v_…",
  "to_village_id": "v_…",
  "troops": { "militia": 3, "archer": 0 },
  "attacker_tactic": "AGGRESSIVE_PUSH",
  "mode": "RAID",
  "intent": "raid"
}
```

Accepted aliases in tick_runner: `tactics_attacker`, `tactic` → normalized to `attacker_tactic`. Default if omitted: `AGGRESSIVE_PUSH`.

### Replay view shape (`replay_view_v1`)

- `frames[]`: `{ idx, tick, phase, events, highlights }`
- `summary`: `{ winner, losses, loot, attacker_tactic_used, defender_tactic_used }`
- Phases typically: `approach`, `clash`, `morale` (turn-based story)

---

## What was UI-MISSING in `aurion_web` (pre v10)

| Gap | Before v10 |
|-----|------------|
| Tactic picker before raid/attack | `doAttackNpc` → `/api/game/quick/raid` with **no** `attacker_tactic` |
| Defender tactic panel | No `SET_DEFAULT_DEFENSE_TACTIC` wiring in village/map |
| Battle replay viewer | Reports showed combat_outcome text only; no `/api/game/replay/` fetch |
| Post-raid replay CTA | No auto-prompt after `RAID_RESULT` |
| VS progress vs combat steps | Quest checklist only; no VS1 script tracker |
| i18n tactic names | Raw tactic IDs only in legacy UI |

`grep tactic\|replay` in `aurion_web` returned **zero** tactic/replay wiring before this pass.

---

## What v10 wires (`aurion_web/js/combat.js`)

| ID | Surface |
|----|---------|
| **TAC1** | Pre-attack modal: squad summary + attacker tactic picker → POST raid with `attacker_tactic` |
| **TAC2** | Defense tactic panel (wall/barracks inspector + village strip) → `set_default_defense_tactic` |
| **REP1** | Reports tab: step-list replay viewer from `replay_view_v1` |
| **REP2** | Post-combat toast CTA → open replay |
| **PVE1** | NPC / target_deck raids flow through TAC1 modal |

Catalog loaded from `GET /api/game/map/tile_explain` → `next_action.tactics_presets` (real backend SSOT).

---

## Honest remaining gaps

- **Animated canvas replay** — v10 ships read-only turn step list; no unit sprites yet
- **`AURION_UI_COMBAT_TACTICS=1`** — tile_explain defender preview requires env flag on server; catalog still available via `next_action`
- **Dungeon replay** — `DUNGEON_RAID` uses separate expedition replay schema; not unified in REP1 yet
- **Register flow (REG1)** — onboard overlay covers farm/train/map; full name/faction/spawn UX partial (onboard portal)
- **Full VS tracker auto-check** — heuristic from `S.status`; replay-watched step uses sessionStorage

---

## Related docs

- [MVP.md](../MVP.md) — battle_report_v0 + battle_replay_v0
- [IMPLEMENTATION_TODO_v10.md](IMPLEMENTATION_TODO_v10.md) — task queue
- [GDD_ALIGNMENT.md](GDD_ALIGNMENT.md) — combat row updated when wired
