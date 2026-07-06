# V34 — UI Runtime Flow Repair

This patch targets the Windows browser evidence from v33:

- `single_scene_contract`
- `reports_loop_linked`
- `no_console_or_page_errors`

It does not add gameplay systems. It strengthens the browser-visible UI layer over the legacy dashboard.

## Changes

- Scene Director now owns a visible `#aurionRuntimeSceneLoopPanel` for the active scene.
- Scene Director hardens active main panel visibility through `applySceneMainHardening`.
- Reports copy explicitly contains `Result / proof / replay / next click`.
- Unsafe direct `dungeonOut.innerText` writes are guarded.
- Runtime flow gate tracks the runtime loop panel and has a visible-child fallback for legacy wrappers.

## Run

```powershell
.\RUN_UI_RUNTIME_FLOW_V34_REPAIR_GATE.cmd
.\RUN_UI_RUNTIME_FLOW_GATE.cmd
```

The first gate proves the repair is wired. The second gate remains the runtime truth.
