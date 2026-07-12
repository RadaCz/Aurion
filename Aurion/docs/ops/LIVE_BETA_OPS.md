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

## Backup & restore (D1 ops minimum, proven 2026-07-12)

**Proven procedure** (`tools/online_backup_restore_smoke_v1.py` — passing
contract, `reports/online_backup_restore_smoke.json`): copy the whole workdir
tree (`game_work/` and, for Studio, `studio_work/`) excluding cache/pyc/log
junk, to a new location; boot the server pointed at the copy. The smoke test
proves a real player and a real order both survive this exact procedure —
not merely that files copied, that the running system reads them correctly
after restart.

```powershell
# stop the running server first (AURION.cmd stop), then:
robocopy _aurion_work_root\serve_and_smoke\game_work <backup_dir>\game_work /E /XD __pycache__ /XF *.pyc *.pyo *.log
# restore: copy <backup_dir>\game_work back over the live workdir, then AURION.cmd play
```

`tools/backup_workdir.py --workdir <wd> --out backups` is a lighter option
(snapshots only the 8 core truth files, rotates old snapshots) — useful for
frequent lightweight checkpoints, but it has **no automated restore
counterpart or passing restore test** (unlike the full-copy method above);
restoring from it means manually copying those 8 files back. Treat the
full-directory method as the trusted rollback path until a restore tool for
this snapshot format exists.

## Code rollback

No git tags/per-release versioning exist yet — `VERSION.txt` has stayed at
`v708` since the initial import (`git log -- VERSION.txt` shows one commit).
Rollback today means finding a known-good commit SHA (`git log --oneline`)
and either `git revert` (preferred, preserves history) or checking out that
SHA into a fresh worktree to run the older code — never `git reset --hard`
on `main` (destroys newer commits). **Recommendation, not started:** tag
each pushed release (`git tag v709` etc.) so rollback has a named target;
flagging this as a gap, not silently adopting a new process.

## Incident runbook (minimum, uses existing tools only)

- **Server unresponsive / stuck port:** `AURION.cmd stop` (kills zombie
  `serve_and_smoke` processes); if that hangs, find the PID via
  `netstat -ano | findstr :8080` (or the active port) and `taskkill /PID
  <pid> /F` directly — do NOT invoke `AURION.cmd stop` through a PowerShell
  `&` call chain (it self-recurses; run it directly from cmd.exe).
- **Tick stall:** `worldProgressBanner` on the client shows a frozen-world
  warning after ≥3 missed polls — first check server logs for a raised
  exception in the tick loop, then restart the server (state persists;
  ticks resume from the last saved `world.json`).
- **Corrupted/unrecoverable workdir:** stop the server, restore the most
  recent backup per the procedure above, restart.
- **Rejected/failing player action reported by a tester:** reproduce with
  the real endpoint the UI calls (not a bypassing shortcut — see CLAUDE.md
  named mistake 13), check `last_rejected` in `/api/game/status`, write a
  failing-first regression test before shipping the fix.

## Do not before F0–F1 PASS

- Public tunnel to friends (solo self-play + autoplayers only until VS1 green)
- DAO/P2E wallet surfaces (`CURRENT_SCOPE.md`)
