# GDD Interface Lock (ENGINE INTERFACE)

Status: **FROZEN (beta)**

This document locks the **engine interface** (commands/events/report schemas) so UI/assets can be built without fear of breaking changes.

## Commands

- `REGISTER`
- `BUILD`
- `TRAIN`
- `SCOUT_SEND`
- `EXPEDITION_SEND`
- `EXPEDITION_START`
- `EXPEDITION_CHOOSE`

### Backward aliases (allowed)

- `DUNGEON_START` → alias to `EXPEDITION_START`
- `DUNGEON_CHOOSE` → alias to `EXPEDITION_CHOOSE`

## Events

- `PLAYER_REGISTERED`
- `VILLAGE_SPAWNED`
- `BUILD_QUEUED`
- `BUILD_FINISHED`
- `SCOUT_REPORT`
- `EXPEDITION_ARRIVED`
- `EXPEDITION_STARTED`
- `EXPEDITION_RESOLVED`

## Report schemas

- `spawn_report_v0`
- `scout_report_v0`
- `expedition_report_v0`
- `dungeon_report_v0` (legacy; may be emitted by older replays)
