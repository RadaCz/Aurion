# Live beta ops (Phase 4)

Solo-dev checklist for moving from local demo to LAN/public beta without changing golden truth.

## Launch

1. **Windows LAN:** `cmd_legacy/RUN_PUBLIC_BETA.cmd` — binds `0.0.0.0`, serves `play.html` + `/api` on one origin.
2. **Set env before launch:**
   - `AURION_PUBLIC_HOST` — LAN IP or domain shown to players
   - `AURION_PORT` — default `8098`
   - `AURION_OPS_API_KEY` — ops endpoints (never commit real keys)

## World scale (`world_config.json`)

Tune under `world_scale` (see `game/mvp/world_config.py` defaults):

| Key | Purpose |
|-----|---------|
| `map_radius_default` | Dev/solo map fetch radius |
| `map_radius_live` | Wider map for beta sessions |
| `npc_camp_density_mult` | More NPC targets without new engine |
| `max_players_soft_cap` | Ops warning threshold |

Apply in workdir config only — do not change tick semantics.

## Rate limits & hygiene

- **Session:** client stores village in `localStorage`; stale sessions auto-repair via `repairMissingVillage()`.
- **API:** use existing confirm flow (`apiPostConfirm`) — rejects surface as player copy, not silent fail.
- **Tick stall:** `worldProgressBanner` shows frozen world when tick stalls ≥3 polls; wire to status page later.
- **Ops policy:** `clients/game_api/service_layers/ops_policy.py` — VS `ui_hide` gates deferred surfaces.

## Observability

- Daily: `python -m tools.run_dev_tests_v1`
- Release: `pytest -n auto`
- Browser gate: `python -m tools.open_beta_browser_gate_v1`
- Deep loop: `python -m tools.deep_progression_autoplayer_v1`

## Do not before F0–F1 PASS

- Public tunnel to friends (solo self-play + autoplayers only until VS1 green)
- DAO/P2E wallet surfaces (`CURRENT_SCOPE.md`)
