# Aurion Game — ALPHA scope (post-MVP)

## Goal
Add a second player-facing loop: **Heroes + Expeditions (text/DnD)**, fully deterministic, auditable (report+replay), tick-based.

## In
- **Hero v1** (1 hero per player)
- **Expeditions v1**:
  - SEND (travel ticks)
  - ARRIVED event
  - START (scene)
  - CHOOSE (deterministic roll)
  - RESOLVE (report + replay)
- **Content templates as data files (JSON)**

## Out (not now)
- Complex combat engine
- Gear/magic/rarity systems
- Dungeon map tiles (later)
- DAO/P2E/monetization

## Definition of Done
Player can: create hero → send expedition → make choices → receive result → view report/replay → see events in feed.

## Baseline
- v103 baseline: legacy EXPEDITION fast-path is stable (report+replay+feed).
