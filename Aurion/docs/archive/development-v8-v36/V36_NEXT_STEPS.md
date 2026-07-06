# V36 Next Steps

Current status: the automated browser runtime gate is green in the user's Windows run (`UI_RUNTIME_FLOW_READY`, score 100/100, no console/page/click errors).

Next correct step is not a new mechanic. It is a short human playtest of `/game/` using the new first-day guide:

1. Start `/game/` normally.
2. Use the guide for Village, Map, Quests, Reports, More.
3. Write only concrete problems:
   - I do not know what to click.
   - The reward is unclear.
   - The report is not useful.
   - The screen still feels noisy.
   - A button looks important but does nothing.
4. Convert the problems into P0/P1/P2 backlog.
5. Fix only P0/P1.

If no human is available, run the deterministic gates:

```powershell
.\RUN_FIRST_DAY_GUIDE_GATE.cmd
.\RUN_UI_RUNTIME_FLOW_GATE.cmd
.\RUN_HUMAN_PLAYTEST_TRIAGE.cmd
.\RUN_HUMAN_PLAYTEST_BACKLOG.cmd
```

A blank human packet must remain incomplete. Do not fake a human pass.
