# V35 Next Steps

1. Run `RUN_UI_RUNTIME_CONSOLE_P1_REPAIR_GATE.cmd`.
2. Run `RUN_UI_RUNTIME_FLOW_GATE.cmd`.
3. If the runtime verdict is `UI_RUNTIME_FLOW_READY`, move to a short human `/game/` playtest.
4. If the runtime verdict is still P1/P0, patch only the new `failed_steps` and the emitted `runtime_errors` details.

Runtime důkaz má přednost před plánem.
