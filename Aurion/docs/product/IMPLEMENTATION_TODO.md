# Implementation TODO — autonomous execution order

> **Rule:** one item → implement → `run_dev_tests_v1` → next. No full pytest unless item touches `service.py` freeze zone.

Last updated: 2026-06-28

| # | ID | Task | Verify |
|---|-----|------|--------|
| 1 | R1 | Research read-only chip in village (active queue or "deferred") | ✅ test + dev lane |
| 2 | B1 | Blueprint/craft golden-loop link when `craft_suggestion` in status | ✅ village.js + test |
| 3 | REP1 | Reports: battle recap summary line when last report has combat | ✅ reports.js + test |
| 4 | D1 | Map dungeon/key hint when player has keys in status | ✅ world.js + i18n |
| 5 | I18N1 | Audit play shell for raw keys; fix any in ui_labels + en/cs | ✅ grep + test |
| 6 | GL1 | Golden loop browser: locale EN↔CS smoke (Phase 1.5) | ✅ test_golden_loop or extend |
| 7 | P5.1 | Studio scope one-pager `docs/product/STUDIO_SCOPE.md` | ✅ doc test |
| 8 | P8.6 | Portal funnel: link from landing to onboard (prominent) | ✅ portal test |
| 9 | DOC | ROADMAP sprint + GDD_ALIGNMENT sync | ✅ docs truth |

**Deferred (human-only):** 2.6 human playtest execution · full auth OAuth · DAO tab · P2E
