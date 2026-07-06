# AAA E2E Integration Status (v12)

## Core
- Deterministic truth serialization and test gates.

## Autonomy
- Supervisor loop with budgets and status snapshots.

## Portal (7070)
- Landing page at `/`.
- Live health polling at `/status/`.

## Studio (8080)
- `GET /health`.

## Game (8098)
- `GET /api/health`.
- Writes: `POST /api/game/command`.
- PvE: `GET /api/game/quests`, `POST /api/game/quests/claim`, `GET /api/game/expeditions`.
- PvP: `POST /api/game/command` with `type="ATTACK"`.
- DAO: `GET /api/dao/proposals`, `POST /api/dao/propose`, `POST /api/dao/vote`.
