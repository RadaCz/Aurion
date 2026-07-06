# Implementation TODO v2 — human-playtest readiness + GDD depth

> **Why this batch:** IMPLEMENTATION_TODO v1 ✅ exposed mechanics. **Weak link = player feel** (playtest v669, social/retention strips, EN mode, post-raid payoff). Each item → implement → `run_dev_tests_v1` → ✅.

Last updated: 2026-06-28

| # | ID | Task | Player value | Verify |
|---|-----|------|--------------|--------|
| 1 | I18N2 | `attention.js`: replace hardcoded CS strings with `t("daily.*")` / `t("retention.*")` | EN users don't see Czech in retention/social strips | grep + i18n test | ✅ |
| 2 | HP1 | Social + act + retention strips: `data-testid` hooks for playtest checklist | Automatable human-playtest gate | static test | ✅ |
| 3 | HP2 | Post-raid loot toast when new battle report (sessionStorage dedupe) | “First fight + loot” payoff in 15 min | reports.js + test | ✅ |
| 4 | ALL1 | Alliance chip in top HUD when `status.alliance` present | Social identity without full alliance UI | shell + i18n + test | ✅ |
| 5 | R2 | Research chip expands: show first queue item name via `label_key` | GDD research visible beyond “coming soon” | village.js + status | ✅ |
| 6 | SEA1 | Season strip always visible when `season_surface` in status (not hidden on village-only) | Pressure/differentiator visible early | shell_rails + test | ✅ |
| 7 | P5.2 | Portal CTA “Browse Studio templates” → `/studio/` with guest chip hint | Second product discoverable | portal test | ✅ |
| 8 | HP-AUTO | `test_human_playtest_wiring_v1.py` — asserts playtest checklist testids exist in play.html/js | CI guards playtest prep | dev glob | ✅ |
| 9 | DOC2 | ROADMAP: Phase 1 close, Phase 4.7+, sprint; GDD alliance/research rows | Truth for agents | docs test | ✅ |

**Deferred:** OAuth auth · full research tree UI · DAO tab · 2.6 human execution (owner)

**After v2:** run human playtest v669 → file issues → IMPLEMENTATION_TODO v3 from triage.
