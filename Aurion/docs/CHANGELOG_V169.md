# Aurion Open Beta – v169 changes

Date: 2026-01-13

## Open Beta one-click UX
- Added data-driven onboarding flow file: `game/mvp/flows/onboarding_v1.json`.
- `/api/game/onboarding/state` now returns 1-based `step` (human UI contract) and stable `status` via computed `all_done`.

## Spawn selection (optional)
- `GET /api/game/spawn/options` now uses a **peek** spawn selector (does not advance the spawn cursor) so the same 3 options remain stable until a player actually chooses.
- Added `POST /api/game/spawn/choose` to allow deterministic selection among `opt_1..opt_3`, then queues `REGISTER` + `SCAN_AREA` with starter pack.

## Determinism notes
- Spawn option preview does not mutate state.
- Actual spawn selection advances cursor only when registration is committed.
