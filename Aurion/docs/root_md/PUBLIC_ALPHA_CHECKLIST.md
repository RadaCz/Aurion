# Public Alpha Checklist (P38)

This checklist defines what must be true before sharing the build publicly.

## 1) Install + run on a clean PC
- [ ] Fresh Windows user can unzip/copy the folder and run `SETUP_AND_RUN_WEB.cmd` (no edits)
- [ ] Script creates venv, installs `-e .`, sets default `AURION_DATA_DIR`, and runs `RUN_WEB.cmd`
- [ ] `AURION_DEV_MODE` is OFF by default (enabled only when explicitly requested)

## 2) UI loop without JSON
- [ ] Player can Register (found village) and reach the main Play UI
- [ ] Map click shows Tile panel + CTA without requiring raw JSON reads
- [ ] Village/resources/queues/troops are visible in the sidebar
- [ ] Action bar supports Build/Train/Scout/Attack from the UI

## 3) NPC target always exists
- [ ] `npc_village_0` is created on init in every new workdir
- [ ] NPC village remains reachable as a target for battle testing

## 4) Quests guide the player
- [ ] Quests list is present and contains enough steps for ~30-60 minutes
- [ ] Rewards are claimable and move the player forward (resources/storage/food)

## 5) Season can end in a controlled way
- [ ] `tools/season_rollover.py --dry-run` shows plan
- [ ] `tools/season_rollover.py --apply` freezes world and writes a season-end report
- [ ] UI shows a clear banner when the world is frozen due to season end

## 6) Logs/health for failure
- [ ] `/api/status` and `/api/game/health` respond when the stack is up
- [ ] Health output shows frozen state and basic workdir diagnostics

## 7) Strict mode in production
- [ ] `AURION_TICKER_STRICT=1` is enabled by default for release scripts
- [ ] Ticker refuses to run when pending `*.tmp` files exist (crash hygiene)

## 8) Baseline locked
- [ ] `RELEASE_ID.txt` declares baseline (`baseline_v3`) and build id
- [ ] Release scripts do not modify locked core unexpectedly

## Quick smoke check
Run:
- `SMOKE_WEB.cmd`
Expected:
- All HTTP probes return 200
- Stack stops cleanly after the probe run
