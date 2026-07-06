P38 — Release “public alpha” checklist

- [ ] Install+run works on a fresh PC via SETUP_AND_RUN_WEB.cmd.
- [ ] SMOKE_WEB.cmd returns success and stops all processes.
- [ ] UI gameplay loop works without opening JSON panes (register → build → train → scout → claim → attack NPC → see report).
- [ ] NPC target exists; fog of war makes scouting meaningful; quests guide 30–60 minutes.
- [ ] Season can end in a controlled, ops-only way: tools/season_rollover.py --dry-run / --apply freezes world and writes reports/season_end_<season_id>.json.
- [ ] Health endpoints clearly show why ticking is stopped (world_frozen + reason=season_end) and UI shows a banner.
- [ ] Logs/health exist for failure triage: /api/game/health, /api/status, /api/game/errors, plus SMOKE_WEB.cmd for quick signal.
- [ ] Strict mode is ON in release runs (AURION_TICKER_STRICT=1) and crash leaves detectable *.tmp files.
- [ ] Baseline is locked (baseline_v3): no writes into repo for balance edits; only AURION_DATA_DIR/config overrides are allowed.
- [ ] Telegram parity (MVP): /start /status /build /train /attack /attacknpc /map /quests /claim /reports work against a running workdir.
