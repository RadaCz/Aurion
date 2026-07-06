# V35 — UI Runtime Console P1 Repair

V34 moved the runtime browser gate from BLOCKED to NEEDS_P1_POLISH. The only remaining failed step reported by the Windows browser run was:

```text
no_console_or_page_errors
```

This patch targets that exact remaining P1.

## Repairs

1. `/api/game/market/list_offers` now returns immediately after its successful 200 response. This prevents the browser-observed 200 followed by a fall-through 404 for the same market read path.
2. `tools/ui_runtime_flow_gate_v1.py` now includes `runtime_errors` in both the JSON report and the one-line command output, so the next console/page/click error is visible immediately.
3. A static repair gate verifies the known fix and diagnostics contract.

## Run

```powershell
.\RUN_UI_RUNTIME_CONSOLE_P1_REPAIR_GATE.cmd
.\RUN_UI_RUNTIME_FLOW_GATE.cmd
```

Expected target after the runtime gate:

```text
UI_RUNTIME_FLOW_READY
failed_steps: []
```

## Layer

This is a focused browser/runtime P1 hardening patch. It does not add gameplay, token, NFT, DAO treasury, payment, daemon, or new Core behavior.
