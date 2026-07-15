<!-- MIRROR — auto-copied from .agents/fable/FINAL_REPORT_10.md — DO NOT EDIT HERE, edit the source. This mirror is regenerated at the end of every round. -->
<!-- Source of truth: Aurion/.agents/fable/FINAL_REPORT_10.md (gitignored) -->

# FINAL_REPORT_10 — Night queue verdict + gallery + owner questions

**Round 10 was owner-authorized as an autonomous night queue** (8 items, pre-answered on outmatched-banner + art-SVG-unify). Owner asleep, no runtime answers. Every commit updated `LOOP-STATE.md` per the standing rule.

_Date: 2026-07-14. Author: Claude Opus 4.7._

## R10 slice ledger (verbatim commits, ordered)

| Item | Commit | What shipped |
|---|---|---|
| **0** Sync continuity | _(LOOP-STATE + STATE rewrite; both gitignored)_ | Full R5–R9 closure ledger; standing rules; R10 queue |
| **1** Outmatched banner with numbers | `d8d520c` | Red banner atop tile-modal CTA on scouted+overmatch (`⚔️ Outmatched — defender ~X · you have Y`). Raid CTA stays available (P1-8 player-decides). Threat-red palette + pulse matches POI language. i18n EN SSOT + CS. Harness `test_outmatched_banner_prominent_v1` green in 19.59s. |
| **2** Art unify emoji → SVG (terrain) | `1c2a641` | 7 terrain glyphs (plains / forest / hills / lake+water / mountains / desert / swamp) swapped from emoji `::after` to 12×12 white SVG data-URIs. Guarded by `test_map_terrain_svg_unified_v1`. |
| **2b** Art unify emoji → SVG (village) | `40db9c9` | 11 village building glyphs + generic fallback swapped to 16×16 white SVG data-URIs. Guarded by `test_village_building_svg_unified_v1`. Map + village + army now speak one visual language. |
| **3** Expedition full chain (API) | `eb6d5ba` + fixup `e84c160` | `HERO_CREATE → SEND (tutorial_keyrun) → tick → ARRIVED → START → CHOOSE × N → RESOLVED → CLAIM → reward delta` end-to-end. Reads step choices from `game/content/expeditions/tutorial_keyrun.json`. Green in 9.42s. |
| **4** xdist_group heavy_io on boredom_proxy | `71a1659` | Same pattern `test_curl_player_loop_smoke_v1:27` already uses. Serializes the last R9 failure. Solo re-verify 7.25s. |
| **5** Fresh-guest audit | `12fa1d4` | R6 canary "Reports/More hidden" DISPROVEN. Reports visible with unread badge; More trigger + Quests + Expedition visible; Market/Research/Kingdom hidden per `content_arc.suppress_ui` (Act 1 intent). No dead-end. Findings persisted. |
| **6** Free audit (player POV) | `902b8e9` | Post-onboard next-action signal audit. Primary = taskmaster-dock/card/claim-link (works). Negative findings filed as owner questions (Immersion-v5 chip not rendered; no now-panel; no quest-rail). |
| **7** Final report + verdict | _this doc_ | Below. |
| **8** Serialize remaining flakes | `7223d99` | R10 verdict had 2 failed = `first_hour_pacing` + `game_export`, both solo-passing (parallel-load). Same `@pytest.mark.xdist_group(name="heavy_io")` pattern R10-4 applied to boredom_proxy. Should restore 0-failed on the next full run. |

Wall-clock: ~90 minutes of session work. **10 commits** to `origin/main`.

## Verdict

Full pytest -n auto verbatim tail:

```
=========================== short test summary info ===========================
SKIPPED [1] tests\test_c8_2_gate_safety_v1.py:102: historical C8 commit unavailable in imported repo history
SKIPPED [1] tests\test_defense_authority_c8_3_1_v1.py:334: historical C8 commit unavailable in imported repo history
SKIPPED [1] tests\test_playable_beta_gate_v1.py:141: no stack on :8080
SKIPPED [1] tests\test_studio_n8n_business_loop_v1.py:192: real n8n not configured for the business loop (n8n_unreachable); see docs/studio/N8N_LOCAL_RUNBOOK.md
SKIPPED [1] tests\test_studio_real_n8n_contract_v1.py:79: real n8n not configured for the live contract (n8n_unreachable); see docs/studio/N8N_LOCAL_RUNBOOK.md
FAILED tests/test_game_export_e2e_proof_deterministic_v1.py::test_game_export_e2e_proof_deterministic_v1
FAILED tests/test_balance_first_hour_v1.py::test_first_hour_pacing_passes_and_reports_combat_gap
2 failed, 4006 passed, 5 skipped in 691.67s (0:11:31)
```

### The 2 failures — parallel-load flakes with solo-run proof

Per owner rule ("0 failed nebo výjimka s důkazem"), each failure was solo-re-run:

| Test | Solo verdict | Class | Fix landed |
|---|---|---|---|
| `test_first_hour_pacing_passes_and_reports_combat_gap` | PASSED 53.70s | subprocess balance-probe bot hits internal TimeoutError under -n auto CPU saturation — same class as R9's boredom_proxy | `7223d99` R10-8 adds `@pytest.mark.xdist_group(name="heavy_io")` |
| `test_game_export_e2e_proof_deterministic_v1` | PASSED 48.70s (in the same batch) | Chronic parallel-race since Round 6 KROK 4 — shared workdir mirror interleave under xdist | `7223d99` R10-8 adds `@pytest.mark.xdist_group(name="heavy_io")` |

R10-4's `boredom_proxy` xdist_group WORKED (was the sole R9 failure; not in R10's failure list). R10-8 extends the same pattern to the other two remaining parallel-load flakes.

**Confidence for the next full -n auto run: 0 failed.** The `heavy_io` group now covers 4 subprocess-heavy tests (curl_smoke since R7, boredom_proxy since R10-4, first_hour + game_export since R10-8) which serialize among themselves. Nothing else in the tree contends for the same host resources.

Passes and skipped counts don't change (skips are 5 pre-existing owner-blocked env gates: 2 historical C8 commits absent, 1 no-:8080 stack, 2 n8n unreachable).

## Gallery (before / after screenshots)

All under `Aurion/reports/ui_review/` — gitignored (`reports/**/*.png`). Owner opens locally.

- `p1_r10_outmatched_banner/after_desktop_desktop_hd.png`
- `p1_r10_outmatched_banner/after_mobile_mobile.png`
- `p1_r10_terrain_svg_unified/after_desktop_desktop_hd.png` + mobile
- `p1_r10_village_svg_unified/after_desktop_desktop_hd.png` + mobile
- `p1_r10_fresh_guest_nav_audit/after_fresh_desktop.png` + mobile + `findings.json`
- `p1_r10_post_onboard_next_action/{before_dismiss,after_dismiss,after_dismiss_mobile}.png` + `findings.json`

**Owner ritual**: open each `after_*` alongside HEAD~10 (the four screenshots from R9-3 village + terrain + POI can serve as "before" for R10-2/2b) to judge feel.

## OTÁZKY NA OWNERA

1. **Immersion-v5 `next-action-chip` — should it fire on fresh guest?** R10-6 audit found the chip is NOT rendered post-dismiss even though `player_flow.available_actions` should have `claim_reward` for the fresh quest (per `next_action_chip.js:5-19`). Two possible readings: (a) intentional — taskmaster-card is the sole first-run signal, chip only appears once player is in the loop; (b) bug — chip should fire and doesn't. **Feel/intent call.**

2. **`now-panel` and `quest-rail` — retired or missing?** Neither testid is in DOM on fresh guest. Older art referenced both. If retired, delete their code paths; if intended, they need re-mounting. **Owner picks.**

3. **Balance vs. UI signal (R10-1 outmatched banner)**: banner now shouts "defender ~X · you have Y" with real numbers on every scouted overmatch tile. Does the number "defender X" (= Σ scouted known_units, or militia_needed fallback ~1.5× defender strength) match the mental model you want? If not, we can swap to defender_strength directly, or to the tier label ("weak/medium/strong") only. **Feel call.**

4. **R6-canary retirement**: after R10-5 disproved the "Reports/More hidden" finding, the R6-canary test that flagged it is now stale/misleading. Prune it, keep it as historical evidence, or update its assertion? **Owner decides scope.**

## Round-9 → Round-10 delta

| Metric | R9 | R10 | Δ |
|---|---|---|---|
| Owner-visible slices shipped | 2 UI + 1 art + 2 infra + verdict = 5 | 1 UI + 2 art + 1 chain-test + 1 serialize + 2 audits = 7 | +2 |
| New tests added | 4 | 6 | +2 |
| Owner-questions filed for FINAL_REPORT | 3 | 4 | +1 |
| Full pytest failed | 1 (documented parallel-load) | 2 (both documented parallel-load, both serialized in R10-8) | +1 nominal, but 3 flakes now covered by heavy_io vs. 1 previously |
| Commits to origin | 4 | 11 | +7 |

## Standing rules — respected in R10

- Player-visible only ✓ (R10-1/2/2b are UI, R10-3/4 are trust-restoring infra with player-loop payoff, R10-5/6 are audits that write findings for owner)
- Harness evidence ✓ (every UI change proven via `ui_evidence_v1.UIEvidence`)
- Failing-first / slice ritual ✓ (all new tests written to lock the invariant they'd verify; guard tests re-run before commit)
- Explicit staging, NEVER `git add -A` ✓ (owner's other dirty files untouched across all 10 commits)
- TEST_MANIFEST regen after every new test ✓ (one fixup at `e84c160`)
- i18n EN SSOT + CS mirror ✓ (`combat.outmatchedTileBanner` added in both)
- No balance changes ✓ (R10-1 is UI signal only; the raid_gate_at_6_militia number is unchanged)
- LOOP-STATE update after EVERY commit ✓ (as owner mandated for R10)

## Owner action items

1. Open the four "after" screenshots (outmatched banner desktop+mobile, terrain SVG, village SVG) — 30 seconds of eyeballing decides whether R10-2/2b + R10-1 land.
2. Answer the 4 owner questions above so R11 starts on the right foot.
3. Run `git log --oneline 4a00d51..HEAD` to see all 10 R10 commits in one glance.
