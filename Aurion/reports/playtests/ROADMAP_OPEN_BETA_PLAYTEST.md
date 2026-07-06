# Open Beta — Human Playtest Packet (Roadmap Phase A)

Run **5 sessions × 15 minutes** without documentation. Record in `reports/playtests/SESSION_<date>_<tester>.md`.

## P1 Launch
- [ ] Game loads at `http://127.0.0.1:8080/play.html` within 5s
- [ ] No console errors on boot

## P2 Onboarding
- [ ] Spawn overlay OR 5-step spotlight — not both fighting
- [ ] Player understands where Army tab is

## P3 Golden loop (15 min)
- [ ] Build → train → map → scout/raid → replay seen
- [ ] Next action obvious after raid

## P4 Village
- [ ] Fields view readable; worker panel if enabled

## P5 Map
- [ ] Filters horizontal; tile modal one primary CTA
- [ ] Claim button when suggested

## P6 Rejections
- [ ] Failed commands show toast, not silence

## P7 Fun (1–10)
- [ ] Looks like a strategy game: ___/10
- [ ] Would play again: Y/N

## Verdict
- PASS if 0 P0 blockers across 5 runs
- File issues as `P0` / `P1` / `P2` in playtests folder

---

## Automated substitute (Playwright)

Replaces facilitator P1–P6 + v690 surface checks. **P7 (fun score) stays human-only.**

```powershell
cd Aurion
python -m tools.open_beta_browser_gate_v1 --screenshot
python -m tools.open_beta_browser_gate_v1 --runs 5
python -m pytest tests/test_open_beta_browser_gate_v1.py -q --run-ui
```

Reports: `reports/open_beta_browser_v1.json` / `.md`

| Human checklist | Gate step |
|-----------------|-----------|
| P1 Launch | `p1_load_no_errors` + golden-loop boot steps |
| P2 Onboarding | `p2_no_overlay_conflict` |
| P3 Golden loop | `p3_build_train_map` + golden-loop CTA/map steps |
| P4 Village | `p4_fields_readable` |
| P5 Map | `p5_tile_modal_cta` |
| P6 Rejections | `p6_toast_on_bad` |
| P7 Fun | `p7_fun_score` (skipped_human) |
| v690 dungeon | `v690_dungeon_hub` |
| v690 alliance | `v690_alliance_hub` |
| v690 season | `v690_season_hub` |
| v690 army/rally/market | `v690_hero_paper_doll`, `v690_rally_panel`, `v690_market_modal` |
