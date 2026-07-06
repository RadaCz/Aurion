# V32 — UI Runtime Flow Gate v1 (ops index)

Canonical historical spec: [docs/archive/development-v8-v36/V32_UI_RUNTIME_FLOW_GATE.md](archive/development-v8-v36/V32_UI_RUNTIME_FLOW_GATE.md).

## OPS/UI contract

Headless **Playwright** gate over `/game/` via the same single-domain stack as players. Verdicts include **`UI_RUNTIME_FLOW_READY`**, `UI_RUNTIME_FLOW_NEEDS_P1_POLISH`, and `UI_RUNTIME_FLOW_BLOCKED`. **Screenshots** under `reports/ui_runtime_flow/screenshots/` are evidence only; pass/fail uses DOM/runtime checks and console/click errors.

## Run (Windows)

```powershell
.\RUN_UI_RUNTIME_FLOW_GATE.cmd
```

Local stack (no browser open): see [docs/operations/WINDOWS.md](operations/WINDOWS.md) (`AURION.cmd play`, `python -m tools.play_launcher_v1`).

Command index: [docs/COMMANDS.md](COMMANDS.md) (`RUN_UI_RUNTIME_FLOW_GATE.cmd`).

## Layer

**OPS/UI** verification only — no Core imports, no truth mutation.
