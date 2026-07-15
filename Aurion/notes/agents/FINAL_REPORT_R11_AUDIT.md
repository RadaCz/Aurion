<!-- MIRROR — auto-copied from .agents/fable/FINAL_REPORT_R11_AUDIT.md — DO NOT EDIT HERE, edit the source. This mirror is regenerated at the end of every round. -->
<!-- Source of truth: Aurion/.agents/fable/FINAL_REPORT_R11_AUDIT.md (gitignored) -->

# FINAL_REPORT R11-audit — Restored-trust ledger

**Owner ask #3 (from R11 FINAL_REPORT_11 questions) + #4:** audit R6–R10
harness tests, categorize click-shaped (real proof) vs. API-shaped
(bypassed CORS), convert API-shaped to click where possible. And extend
the Kovárna test with a genuine unlocked-army variant.

_Date: 2026-07-15. Author: Claude Opus 4.7._
_Commit: `d499b1f` (single audit slice; 6 files, all pushed to origin/main)._

## Audit table (23 pre-R11 harness tests + 9 R11 tests already known)

| test file | pre-audit verdict | trust status |
|---|---|---|
| test_ui_evidence_harness_smoke_v1 | layout-only | ✓ trusted |
| test_map_fullscreen_toggle_v1 | click-shaped | ✓ trusted |
| test_map_pan_live_v1 | click-shaped | ✓ trusted |
| test_p2_sweep_screens_modals_v1 | click-shaped | ✓ trusted |
| test_current_task_panel_no_overlap_1920_v1 | setup-only-api | ✓ trusted |
| test_map_filter_legend_no_overlap_v1 | click-shaped | ✓ trusted |
| test_tile_modal_context_ctas_v1 | click-shaped | ✓ trusted |
| test_tile_selection_no_auto_reopen_v1 | click-shaped | ✓ trusted |
| test_claim_cta_vanishes_after_click_v1 | click-shaped | ✓ trusted |
| test_map_terrain_glyphs_v1 | click-shaped | ✓ trusted |
| test_map_poi_threat_glow_v1 | click-shaped | ✓ trusted |
| test_unit_icons_all_three_v1 | setup-only-api | ✓ trusted |
| test_expedition_hall_click_through_v1 | click-shaped | ✓ trusted |
| test_village_building_glyphs_v1 | click-shaped | ✓ trusted |
| test_outmatched_banner_prominent_v1 | setup-only-api | ✓ trusted |
| test_map_terrain_svg_unified_v1 | click-shaped | ✓ trusted |
| test_village_building_svg_unified_v1 | click-shaped | ✓ trusted |
| test_fresh_guest_nav_audit_v1 | setup-only-api | ✓ trusted |
| test_post_onboard_next_action_audit_v1 | click-shaped | ✓ trusted |
| **test_expedition_full_chain_v1** | pure API-shaped | ⚠ relabeled: API-integration only, click sibling in `_ui_v1` |
| **test_p2_deep_modal_sweep_v1** | hybrid (JS openers) | ✓ + new nav-button-click sibling added |
| **test_attack_without_scout_warning_v1** | hybrid (openAttackModal bypass) | 🔴 rewritten → **xfail: real bug surfaced** |
| **test_scout_to_raid_chain_v1** | hybrid (API-raid fallback) | 🔴 fallback removed → **xfail: real bug surfaced** |
| _R11 native tests (9 files, all click-shaped or layout-only)_ | ✓ | ✓ trusted |

## 🔴 Bugs surfaced by removing the bypasses

### Bug A — P1-8 promise unreachable from tile UI (from test_attack_without_scout_warning_v1)

Original R6 test called `openAttackModal(x,y,5)` in JS to open the attack modal directly, then asserted the "unknown risk" warning banner rendered. That proved the modal RENDERS the warning IF opened — not that a real player click can reach it.

Rewritten with real clicks (Map nav → tile → primary CTA), the tile-modal on an UNSCOUTED foreign tile shows **Scout**, NOT **Raid**. So a player can't reach the P1-8 warning banner without first scouting the target. The R6 promise "attack without scout is allowed with a warning" holds inside the modal itself, but the path INTO that modal from unscouted state doesn't exist in the current tile-modal render code (world.js only exposes Scout primary on `!scouted` foreign tiles).

**Owner decision needed:**
- (a) restore a raid-primary-with-warning branch to the tile modal for unscouted foreign tiles (matching R6 spec)
- (b) retire the P1-8 promise and document "scout first, then raid" as the intended flow

### Bug B — R9-1 scout→raid chain last mile broken (from test_scout_to_raid_chain_v1)

Original R9-1 test had this at STAGE 5b: "if the UI click didn't queue a travel, fall back to calling `/quick/raid` directly via `api_post_json`, then continue asserting". That fallback masked a real UI failure as a passing verdict — the test was green because the API path worked, not because the click worked.

Removing the fallback exposes: the attack-modal-confirm click IS found and IS successfully clicked (`confirm_click=='confirmed'`), but no travel appears in `/api/game/status` post-click. So the confirm-button → raid queue path is broken. The R9-1 chain that owner accepted as "end-to-end via clicks" was in fact partly API-driven.

**Owner decision needed:**
- (a) fix the attack-modal-confirm click path so it actually queues the raid the way the API call does
- (b) document the current flow as "scout → tile modal Scout button (not Raid) → dev tick → future flow" and retire the R9-1 click chain claim

Both bugs are marked `xfail(strict=False)` so a future fix produces an XPASS signal automatically.

## Trust ledger — what changed

| aspect | before R11-audit | after R11-audit |
|---|---|---|
| Tests with hidden CORS-bypass proof | unknown (assumed real) | 4 identified, all addressed |
| API-shortcut fallbacks in "UI click" tests | 1 hidden inside R9-1 | removed, real bug surfaced |
| Player-facing bugs known via failing test | 0 | 2 (both xfailed with owner-visible reasons) |
| Nav-button click wiring proven | implicit (via app.js code review) | explicit in `test_modal_nav_buttons_open_expected_modal_v1` |
| Kovárna → drawer strong assertion | tolerated locked-panel branch | now proven end-to-end when army is unlocked |

## Owner ask #4 (extend Kovárna with unlocked army) — done

New test: `test_click_kovarna_opens_workshop_drawer_when_unlocked_v1` in
`tests/test_building_click_routing_v1.py`. Setup builds barracks via API
(harness setup only), then clicks Kovárna tile (real DOM click). Asserts:
1. activeTab == "army"
2. NOT armyLocked (barracks bypassed the soft-lock)
3. gearDrawer element exists in DOM
4. gearDrawer.hasAttribute("open") — the strong assertion R11-3's original
   test avoided by tolerating the locked-panel branch as an escape hatch

GREEN in 33.44s (as part of the 4-test file suite).

## Owner questions

1. **Bug A (P1-8 unreachable)**: (a) restore raid-primary-with-warning on unscouted tiles, or (b) retire the P1-8 promise as spec? Small slice either way.

2. **Bug B (R9-1 chain broken last mile)**: (a) fix attack-modal-confirm click path, or (b) update the chain claim to reflect current behavior? Either way needs a debug session on `combat.js:confirm` handler.

3. **XFAIL policy going forward**: R11-2 (1280 village overflow), Bug A, Bug B all use `xfail(strict=False)`. If any silently starts passing (XPASS), pytest still doesn't flag it — do you want `strict=True` so a surprise fix requires an explicit un-xfail commit?

## Verify

- `git log --oneline 028f434..HEAD` → 1 commit for the whole audit
- 12 tests exercised in the audit cluster: **12 passed, 2 xfailed in 209.13s**
- No unexpected failures; the two xfails are documented player-facing bugs, not test-suite regressions
- Full pytest -n auto NOT re-run this session (audit didn't change production code, only test files + one JS/CSS from R11-7); previous R11 verdict `4018 passed / 5 skipped / 1 xfailed` remains the last full verdict on `main`
