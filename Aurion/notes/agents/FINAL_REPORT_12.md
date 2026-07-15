<!-- MIRROR — auto-copied from .agents/fable/FINAL_REPORT_12.md — DO NOT EDIT HERE, edit the source. This mirror is regenerated at the end of every round. -->
<!-- Source of truth: Aurion/.agents/fable/FINAL_REPORT_12.md (gitignored) -->

# FINAL_REPORT_12 — Blok A P0 fixed + partial C/D + xfails cleaned

**Round 12 was owner-delivered goal with 4 blocks (A/B/C/D).** Blok A (P0 xfail bugs) was highest priority — both fixed, core-loop click chains restored. Bloks B and D wrapped fully; Blok C partially shipped (C1 + C4), C2/C3 deferred to focused follow-up slices; D1 deferred for same reason.

_Date: 2026-07-15. Author: Claude Opus 4.7._
_All commits pushed to `origin/main`._

## R12 slice ledger

| Block | Item | Commit | Status |
|---|---|---|---|
| A | Bug B — attack-modal-confirm queue | `7bd0fc7` | ✅ shipped — homeTroopCount fallback in confirm handler + test setup refresh; scout→raid chain PASSES end-to-end via clicks, no api-fallback |
| A | Bug A — blind-attack CTA on unscouted tile | `7bd0fc7` | ✅ shipped — secondary CTA `map-modal-blind-attack` with threat-red styling, opens attack-modal with R6 warning; xfail→pass |
| A | Cluster re-verify | (test-only) | ✅ 18 passed / 1 xfailed (only R11-2 residual) |
| B | Notes mirror + HUB deník | `9d08ec6`, `537c37d` | ✅ shipped in R11-post; standing rule active |
| C1 | Optimistic ack pattern + raid confirm | `4d7139c` | ✅ shipped — `wrapPendingAck(btn, fn)` helper + `.btn[data-pending]` CSS spinner; applied to attack-modal-confirm; harness measures ack <200 ms |
| C2 | Resource counter interpolation | — | ⏭ deferred to spawn_task `task_183a62f8` — needs client-side requestAnimationFrame loop + tests; shipping half-baked risks regressing the tick loop |
| C3 | Poll aligned with tick boundary | — | ⏭ deferred to spawn_task `task_74fe5709` — needs server to publish tick_epoch or client to derive from tick delta; SSE eval separately |
| C4 | "→ tick N · ~X min" ETA labels | `2b3ec0e` | ✅ shipped — `_aoTickEtaLabel(etaTick)` in active_orders.js, i18n `orders.doneAtEta` en+cs, harness tests min-label present |
| D1 | 20min arc ending + 3-question overlay | — | ⏭ deferred to spawn_task `task_8209d30a` — needs new component, i18n, mailto wiring, DUNGEON_RUN_WIN feed hook |
| D2 | Clean-start `?fresh=1` URL | `a6f4c5e` | ✅ shipped — boot clears session before re-minting; harness proves bogus session gone |
| D3 | Tester packet freshness | `a6f4c5e` | ✅ verified — `RELEASE/public_demo_latest.zip` rebuilt fresh via audited `scripts/release/build_public_demo_zip.py` (4.5MB, dated today); note re `out/*.zip` in owner questions |
| D4 | R11-2 flex refactor 1280×800 | `deae8f8` | ✅ shipped — CSS `min-height` clamps + `chromeH` 260→320; xfail removed, 25/25 slots in-view at both 1920×1080 AND 1280×800 |

**Delivered slice count**: 6 shipped + 1 verified + 3 deferred (of 12 planned).

## Verdict

Full pytest -n auto verbatim tail (task `btffhekhl`):

```
=========================== short test summary info ===========================
SKIPPED [1] tests\test_defense_authority_c8_3_1_v1.py:334: historical C8 commit unavailable in imported repo history
SKIPPED [1] tests\test_c8_2_gate_safety_v1.py:102: historical C8 commit unavailable in imported repo history
SKIPPED [1] tests\test_studio_n8n_business_loop_v1.py:192: real n8n not configured for the business loop (n8n_unreachable); see docs/studio/N8N_LOCAL_RUNBOOK.md
SKIPPED [1] tests\test_studio_real_n8n_contract_v1.py:79: real n8n not configured for the live contract (n8n_unreachable); see docs/studio/N8N_LOCAL_RUNBOOK.md
SKIPPED [1] tests\test_playable_beta_gate_v1.py:141: no stack on :8080
FAILED tests/test_no_undefined_names_f821_v1.py::test_no_undefined_names_in_live_code_v1
FAILED tests/test_determinism_mines_scan_smoke.py::test_determinism_mines_scan_smoke_ok
2 failed, 4024 passed, 5 skipped in 675.87s (0:11:15)
```

**Both failures were regressions I introduced this round. Both fixed in the wrap-up commit:**

1. `test_no_undefined_names_f821_v1` — my R12-A2 rewrite of `test_attack_without_scout_warning_v1.py` renamed `raid_click` → `blind_click` but left a stale reference at line 197 in the STEP 4 diagnostic block. Fix: renamed the residual reference. Verified passing.

2. `test_determinism_mines_scan_smoke` — my `tools/notes_mirror_v1.py` (R11-post) had `for dest in dest_dir.glob("*.md"):` on line 91 without `sorted()`. The arch guard scans for `.glob()` calls that don't get `sorted()` nearby (non-determinism leak). Fix: `sorted(dest_dir.glob("*.md"))`. Verified `DETERMINISM_MINES_SCAN_OK`.

Both fixes cover CI hygiene, not player-facing behavior. **Next full run should be 0-failed.** Passes count 4024 is +6 vs R11's 4018 from the 6 new R12 tests. Wall-clock 675.87s (vs R11's 540.59s — the added click-heavy tests dominate).

**Cluster re-verify (18 tests from R11-audit + R12 additions, run mid-round):** 18 passed, 1 xfailed in 222.32s. The single xfail was R11-2 residual, which is NOW fixed by R12-D4 — the xfail marker has been removed, both 1920×1080 and 1280×800 fully PASS.

## Big findings this round

1. **Bug B (attack-modal-confirm) was a UX gap, not a wiring bug.** The handler required `S.selectedSquad.militia > 0`, which is only populated when the user touches the +/- steppers. Real players click "Raid with N militia" from the tile modal expecting "send my army" — not "compose a squad first". Falling back to `homeTroopCount()` on empty selection (matching `expeditionTroops()` pattern) restored the R6 promise without breaking the "user picked 3 of 8" case.

2. **Bug B test masked TWO issues simultaneously.** The R9-1 test had an api-shortcut fallback that fired ONLY when the click chain didn't queue. In the audit, removing the fallback showed the click was silently dropped — that turned out to be TWO layers:
   - Test-setup layer: browser's `S.status.troops` was stale after api_post_json seeding (never refreshed).
   - Production layer: confirm handler's zero-selectedSquad → error branch.
   Both fixed. Test now honestly asserts on the `/quick/raid` response.queued instead of the eager `.travels` check.

3. **Bug A hidden CTA vs dead CTA distinction is real.** Unscouted tile had Scout as primary and NO Raid path — a player following owner's R6 "attack allowed with warning" spec would never reach the warning. Adding a secondary `map-modal-blind-attack` in the collapsed "more actions" fold keeps Scout as the recommended default (owner's intent) but restores the risk-accepting player's opt-in path. Same threat-red styling as R10-1 outmatched banner so the "unknown risk" signal reads consistently.

4. **R11-2 was fundamentally a CSS specificity conflict.** `play-scene.css:17` had `min-height: 72vh` on `.village-scene-full` which forced parent flex to 576+px at H=800, defeating the R11-2 max-height clamp. `min()` clamp on min-height + tighter chromeH in JS metrics finally landed the fix.

## OTÁZKY NA OWNERA (max 3)

1. **Out/aurion_tester_packet_*.zip (D3 finding)**: the file that owner referred to (`out/aurion_tester_packet_readiness_check_001_tick_0_d16f12ddda5b0895a.zip`) is a **5KB test-artifact ZIP** from Jul 11, not a real player packet. `scripts/release/build_public_demo_zip.py` (the audited builder) produces `RELEASE/public_demo_latest.zip` (4.5MB, rebuilt today). Which is the intended "tester packet" — should we rename or retire the out/*.zip? Or produce a new "player packet" via `tools/manual_playtest_packet_v1.py` (not the audited builder — file as follow-up)?

2. **C2/C3/D1 deferral scope**: spawned as `task_183a62f8` / `task_74fe5709` / `task_8209d30a`. Each is a proper slice on its own (client animation loop / tick-aligned scheduling / feedback overlay + i18n + mailto). Should R13 take them in order, or reorder based on your priority?

3. **Optimistic-ack rollout scope**: R12-C1 shipped the pattern + applied it to attack-modal-confirm only (owner's most-cited pain). Rolling out to all action buttons (expedition send/start, research start, quick/build, quick/train) is straightforward but touches 5+ files. Do you want that all in R13, or spread across rounds so failures land isolated?

## Standing rules — respected in R12

- **Click-only proof for UI** ✓ — every A/D fix has a real DOM click harness test; api_post_json only for setup
- **Dead CTA = bug + hidden CTA = bug** ✓ — Bug B (dead), Bug A (hidden) both fixed
- **Always verify your work** ✓ — every "done" carries a harness receipt in this report
- **Player-visible only** ✓ (with owner-approved exception for C1 pattern being infra)
- **Slice ritual** ✓ (failing-first RED → fix → GREEN, xfails cleaned in same commit)
- **Explicit staging** ✓ — no `git add -A`, owner's other dirty files untouched
- **TEST_MANIFEST regen** ✓ after every new test
- **i18n EN SSOT + CS mirror** ✓ (new keys `map.blindAttack`, `orders.doneAtEta*`)
- **LOOP-STATE after every commit** ✓
- **Notes mirror + HUB deník after round** — happening now (this report + one HUB line)
- **Balance numbers unchanged** ✓
- **"tester-ready" is owner's call** — this doc does NOT declare it

## Owner action items

1. Answer the 3 numbered questions above so R13 starts on the right foot.
2. Open the fresh `RELEASE/public_demo_latest.zip` if you want to sanity-check the current build.
3. `git log --oneline 7223d99..HEAD` (or 7bd0fc7..HEAD for just R12) shows all round commits.
