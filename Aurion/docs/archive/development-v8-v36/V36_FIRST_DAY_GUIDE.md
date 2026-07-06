# V36 — First Day Guide v1

V35 proved the browser runtime flow: `/game/` loads, five scenes click through, dashboard noise is under control, and console/page/click errors are clean.

V36 adds a small UI-only first-day guide above the scene body. It is a deterministic human-proxy guidance layer, not a claim that humans find the game fun.

The guide answers four questions in every scene:

- What should I click now?
- Why does it matter?
- What reward/result should I look for?
- Where do I go next?

## Scenes

- Village: choose a pad, start one safe build, open reports after reward.
- Map: pick a nearby tile, scout/travel, read report result.
- Quests: use quests as the first-day task list, not as another dashboard.
- Reports: read result, proof, replay and next click.
- More: keep advanced systems available without starting there.

## Guardrails

- UI-only.
- No backend calls.
- No command endpoints.
- No Core or truth-state mutation.
- No token/NFT/DAO treasury/payment/daemon behavior.
- Human playtest still has authority over fun and clarity.

## Run

```powershell
.\RUN_FIRST_DAY_GUIDE_GATE.cmd
.\RUN_UI_RUNTIME_FLOW_GATE.cmd
```

Expected static verdict:

```text
FIRST_DAY_GUIDE_READY
```
