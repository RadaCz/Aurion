# V36 Agent Report — First Day Guide

## Verdict

FIRST_DAY_GUIDE_READY

## What changed

Added `ui_first_day_guide_v36.js`, a UI-only human-proxy guide for the five `/game/` scenes. It sits above the active scene and gives the player a compact action -> reward -> report/proof -> next-click path.

## Why

After v35, the runtime browser flow is green. The next problem is no longer technical loading or console failure; it is player comprehension. V36 addresses likely first-day confusion without claiming a real human playtest result.

## Boundaries

No Core change. No tick/replay/proof change. No new mechanics. No Web3/token/NFT/payment/DAO treasury. No daemon.

## Verification

Run:

```powershell
.\RUN_FIRST_DAY_GUIDE_GATE.cmd
.\RUN_UI_RUNTIME_FLOW_GATE.cmd
```

Runtime proof remains superior to this report.
