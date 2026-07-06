# V26 Player Stage Shell

Purpose: stop `/game/` from looking like a developer dump after the synthetic-player, first-screen, one-more-click, and browser-console gates passed.

This is a UI-only presentation layer. It does not mutate Core, game state, tick state, service.py, tick_runner.py, Studio, DAO, token, NFT, payment, replay, or proof logic.

## What it adds

- `clients/game_api/web_ui/ui/modules/ui_stage_shell_v26.js`
- `tools/ui_stage_shell_gate_v1.py`
- `tests/test_ui_stage_shell_v26.py`
- `tests/test_ui_stage_shell_gate_v1.py`
- `RUN_UI_STAGE_SHELL_GATE.cmd`
- `RUN_UI_STAGE_SHELL_GATE.sh`
- `reports/ui_stage_shell/*`

## Player panes

The existing Map / Village / Quests / Reports / More buttons become presentation panes:

- Village: village scene and home/building surfaces.
- Map: map card as the main stage.
- Quests: daily/weekly/quest surface.
- Reports: activity feed, report journal, replay/proof path.
- More: advanced systems such as hero, market, alliance and tick summary.

## Public-mode reduction

The shell hides debug/dev surfaces in normal player mode:

- Doctor
- status output
- action bar
- dev console
- `[data-dev-only="1"]`

They are not deleted. They are only hidden unless `body.devMode` is active.

## Start card behavior

The first-start card stays visible for a new player. Once an existing session/player key is present, the shell applies `aurion-player-started` and hides `#betaRootActions`, so onboarding does not remain as a dead hero block after the player has already started.

## Verdict target

- player sees one main stage at a time,
- Village is the default stage,
- Map becomes a real stage, not one section in a huge scroll dump,
- Reports and Quests are discoverable but not mixed into every screen,
- advanced systems are still reachable through More,
- the shell has no mutating network calls.

## Manual verification

1. Start local online stack.
2. Open `/game/`.
3. Click `Založit vesnici`.
4. Verify the start card disappears after session/player exists.
5. Click Village / Map / Quests / Reports / More.
6. Verify only the matching stage is dominant.
7. Verify Developer/Doctor/ActionBar surfaces are hidden unless `body.devMode` is active.

## Gate

```powershell
RUN_UI_STAGE_SHELL_GATE.cmd
```

Expected:

```text
PLAYER_STAGE_SHELL_READY
stage_shell_score: 100/100
failed_steps: []
```
