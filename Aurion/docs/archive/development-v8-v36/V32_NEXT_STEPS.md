# V32 Next Steps — Runtime Flow Truth

V32 adds the runtime browser gate. The next action depends on the gate result:

1. If `UI_RUNTIME_FLOW_READY`: run a real human `/game/` playtest and fill the manual packet.
2. If `UI_RUNTIME_FLOW_NEEDS_P1_POLISH`: fix only the named P1 scene links or console errors.
3. If `UI_RUNTIME_FLOW_BLOCKED`: do not add mechanics; repair the first blocked runtime step.

Suggested command:

```powershell
.\RUN_UI_RUNTIME_FLOW_GATE.cmd
```

When using ngrok/staging:

```powershell
python -m tools.ui_runtime_flow_gate_v1 --base-url https://YOUR-TUNNEL.ngrok-free.dev --report-dir reports/ui_runtime_flow_tunnel
```

Keep UI consolidation freeze active: no Web3, no new combat, no new Guardian, no payment, no backend rewrite.
