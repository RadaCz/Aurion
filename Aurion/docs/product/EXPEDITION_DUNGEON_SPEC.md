# Expedition → Dungeon Loop (player spec)

> **Canonical UI:** `aurion_web/play.html` · **Backend truth:** `game/mvp/` + `game/alpha/expeditions.py`  
> **North star:** [VERTICAL_SLICE_1_0.md](../VERTICAL_SLICE_1_0.md) steps 6–7  
> **Combat tactics:** [COMBAT_TACTICS_SPEC.md](COMBAT_TACTICS_SPEC.md)

## Player journey

```mermaid
flowchart TD
  A[Map: dungeon POI visible after scout] --> B{Has dungeon key?}
  B -->|No| C[Map guide → expedition tile]
  C --> D[Send hero — EXPEDITION_SEND]
  D --> E[Hero travels N ticks]
  E --> F[Toast: Hero arrived]
  F --> G[Start expedition — EXPEDITION_START]
  G --> H[Text modal: scene + choices]
  H --> I[EXPEDITION_CHOOSE per step]
  I --> J{Run complete?}
  J -->|No| H
  J -->|Yes| K[EXPEDITION_CLAIM + key toast]
  K --> L[HUD shows dungeon_keys]
  B -->|Yes| M[Dungeon POI: Enter with tactic]
  L --> M
  M --> N[DUNGEON_RAID + attacker tactic]
  N --> O[Battle report + replay]
```

## Step-by-step (what the player sees)

1. **Map** — 🏚️ dungeon POI on scanned tiles; side panel shows tier and militia count.
2. **No key** — guide chip points to an expedition/explore tile; side panel offers **Send hero on expedition**.
3. **March** — activity rail / map banner shows hero expedition travel with ETA ticks.
4. **Arrival** — banner/toast: *Hero arrived — start expedition* → tap **Start**.
5. **Text adventure** — parchment modal: scene prose + choice buttons (axe, defend, left/right, etc.).
6. **Complete** — toast: *Dungeon key earned*; HUD key badge updates (`dungeon_keys`).
7. **Dungeon entry** — at POI with key: tactic picker → **Enter dungeon** → tactical rooms resolve via `DUNGEON_RAID`.

## API commands

| Command | Payload (required) | When |
|---------|-------------------|------|
| `EXPEDITION_SEND` | `hero_id`, `expedition_key`, `from_village_id` | Player sends hero from village |
| `EXPEDITION_START` | `expedition_id` | After status `ARRIVED` |
| `EXPEDITION_CHOOSE` | `expedition_id`, `choice_id` | Each text-adventure choice |
| `EXPEDITION_CLAIM` | `expedition_id` | After status `RESOLVED` |
| `DUNGEON_RAID` | `x`, `y`, `troops`, `choice`, optional `tactic` | Key-gated dungeon tactical combat |

Legacy aliases: `EXPEDITION` (start), `DUNGEON_ENTER` → expedition start.

## Read endpoints

| Endpoint | Returns |
|----------|---------|
| `GET /api/game/status` | `dungeon_keys`, `keys_owned`, `hero`, `travels`, `map_guidance`, `world.expedition_travel_ticks` |
| `GET /api/game/expeditions?player_id=` | `{ items[], now_tick }` — per-player expedition instances |
| `GET /api/game/expeditions/{id}?player_id=` | `{ expedition, cta, current_scene?, now_tick }` |
| `GET /api/game/expedition_templates` | Catalog (`ruins_01`, `tutorial_keyrun`, …) |
| `GET /api/game/map/tile_explain?x=&y=` | `expedition`, `expedition_node`, `dungeon`, `actions[]` at tile |

### Status / expedition fields

| Field | Source | UI use |
|-------|--------|--------|
| `dungeon_keys` | `status_cli.py` sum of key items | HUD badge, dungeon gate |
| `keys_owned` | item fungibles | fallback key count |
| `hero.id`, `hero.fatigue` | heroes.json projection | send gate, portrait |
| `travels[]` | march events | may include `EXPEDITION` type |
| `map_guidance.recommended_target.kind` | `expedition` \| `dungeon` | side panel CTA |
| `world.expedition_travel_ticks` | balance | ETA hint |

**Gap:** `/api/game/status` does **not** yet expose a single `active_expedition` object — UI polls `/api/game/expeditions` and marches in `travels`.

### Expedition instance statuses (`expeditions.json`)

| Status | CTA | UI |
|--------|-----|-----|
| `SENT` | `TRAVELING` | march chip, ETA |
| `ARRIVED` | `READY_TO_START` | arrival banner → Start |
| `IN_PROGRESS` | `NEEDS_CHOICE` | text modal |
| `RESOLVED` | `RESOLVED` | claim + key toast |

Feed events: `EXPEDITION_SENT`, `EXPEDITION_ARRIVED`, `EXPEDITION_DD_STARTED`, `EXPEDITION_DD_CHOSEN`, `EXPEDITION_RESOLVED`.

## What exists vs UI (2026-06-28)

| Layer | Exists | Wired in `aurion_web` |
|-------|--------|----------------------|
| Text scenes + d20 | ✅ `expedition_engine.py`, `ruins_01.json`, `expedition_scenes_v1.json` | ✅ `expedition.js` modal |
| Send / travel / start / choose / claim | ✅ `tick_runner`, `alpha/expeditions.py` | ✅ map panel + modal |
| Dungeon key drops | ✅ `dungeon_key_drops_v1.json` | ✅ HUD + toast |
| Dungeon POI + DUNGEON_RAID | ✅ `dungeon_raid.py`, `world.js` POI | ✅ key gate + tactic modal |
| Tactics picker (PvE) | ✅ `combat.js` | ✅ dungeon entry uses same picker |
| Telegram expedition UI | ✅ `ui_expedition.js` | — (reference only) |
| Status `active_expedition` | ❌ not on status | poll expeditions API |

## Vertical Slice coverage

| VS step | Expedition/dungeon coverage |
|---------|----------------------------|
| 5 — NPC battle + replay | Separate loop (combat.js) |
| 6 — salvage/craft | Post-raid loot |
| 7 — Enter dungeon tier 1 | **This spec** — key from expedition → dungeon raid |
| 8 — Next goal | VS widget step 7 (`dungeon_keys`) |

## i18n

All player strings use `expedition.*` and existing `map.*` keys in `aurion_web/i18n/en.js` + `cs.js`. Scene choice labels come from server template text (EN in content); future: `label_key` on choices.

## Implementation tasks

See [IMPLEMENTATION_TODO_v11.md](IMPLEMENTATION_TODO_v11.md) — EXP1–EXP8.
