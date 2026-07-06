# V33 Next Steps

Run the real browser gate again on Windows:

```powershell
.\RUN_UI_RUNTIME_FLOW_GATE.cmd
```

Expected improvement: the previous v32 failures `single_scene_contract` and `reports_loop_linked` should be gone.

If `UI_RUNTIME_FLOW_READY` appears, move to one human `/game/` pass.
If a new P1/P0 appears, fix only that failed step and do not add gameplay features.

Next likely patch:

- V34 — Runtime Flow Result Fix, only if the v33 browser report shows a remaining failed step.
- Otherwise V34 — Human Playtest Packet From Runtime-Ready Build.
