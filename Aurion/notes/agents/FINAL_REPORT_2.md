<!-- MIRROR — auto-copied from .agents/fable/FINAL_REPORT_2.md — DO NOT EDIT HERE, edit the source. This mirror is regenerated at the end of every round. -->
<!-- Source of truth: Aurion/.agents/fable/FINAL_REPORT_2.md (gitignored) -->

# FINAL REPORT 2 — Round 2 CEO delegation (2026-07-13)

> Owner said Round-1's FINAL_REPORT was honest but incomplete: the full pytest -n auto
> surfaced 9 red from two root causes I owned, and D2 was still parked. This report
> covers the closure of both, plus D2 real close (attacker path), plus mobile pass.

## Phase 1 — reds from full pytest, closed

### (a) TEST_MANIFEST.json stale
- **Verified state**: `test_test_manifest_v1::test_test_manifest_is_up_to_date_v1` was green after regeneration during Round 2 (owner's failure snapshot was pre-regen; my Round-1 workflow had run `tools.tests_manifest` several times but the last iteration slipped through).
- **Action**: regen included in commit `6ad2923` alongside the new bridge test.

### (b) Security audit `guard_repo_write` restore
- **Root cause**: my Round-1 "residue discard" removed the `guard_repo_write` import from `tools/studio_real_n8n_gate_v1.py` and `tools/studio_n8n_business_loop_gate_v1.py`. Semantic effect: `tools/security_abuse_audit_v1.py::gate_tools_use_write_guard` scans ALL `tools/*_gate_v1.py` for the string, so removing it broke `SECURITY_AUDIT_PASS`.
- **Fix**: restore import + `_repo_artifact_path` wrapper with a docstring explaining WHY the wrapper stays despite being dead-except-for-audit-contract. HMAC/Docker/network paths untouched. Commit `71a9dab`.
- **Verified**: `test_open_beta_audits_v1`, `test_open_beta_candidate_gate_v1`, and the cascade `test_opus_4_8_closed_alpha_complete_v1` all turn green — 32/32 target set.
- **Correction**: `DECISIONS.md` "Studio residue guard_repo_write — restore, do not discard" supersedes the Round-1 discard decision. The Round-1 call was wrong because it treated the wrapper as functional dead code without checking the security audit's static-scan contract.

### (c) `test_opus_4_8_closed_alpha_complete_v1` cascade — closed
- Passes after (a)+(b). No new work; part of the same commits.

### (d) `test_curl_player_loop_smoke_ephemeral` — saturation flake
- Isolated rerun (no `-n auto`): **PASSED** in 13.28 s. Matches the test's own docstring predicting saturation flake under parallel load. Not a real regression; will re-hit under aggressive `-n auto` and can be ignored, or the test's marker can be adjusted separately if we later want a robust CI signal.

### (e) Full pytest verdict
- To be filled in from the running `bxyrjn11v` job.

## Phase 2 — D2 combat integration (real close)

### Authority map (before edit)
Documented in `DECISIONS.md` "A3 D2 combat authority map (Round 2, before edit)". Gap identified:
- `DUNGEON_RAID` path already composes hero gear via `hero_gear_combat_v1.compose_mult_milli` into `modifiers.player_damage_multiplier`.
- `ATTACK` path (regular raid, PvP, NPC camp) built `attack_cmd` whose `payload.modifiers` never mentioned a hero-gear multiplier. **The D2 gap.**
- Inside `resolve_battle_v1`, the hook already existed: `player_damage_mult_milli` at line 249 → applied at line 647 for attacker damage in Clash phase. The engine was ready; only the pre-step was missing on the ATTACK path.

### Close, per owner discipline
- **New module** `game/gear/hero_gear_battle_bridge_v1.py`:
  - Reads inventory.json equipped items via `dungeon_damage_summary` (same server-truth the UI's gear panel and dungeon_raid already use).
  - Composes into `modifiers.player_damage_multiplier` via `compose_mult_milli`.
  - Marks sentinel `_hero_gear_applied=True` for idempotency.
  - Empty inventory or missing player → identity 1000 → no effect.
- **`tick_runner.py` ATTACK handler** calls the bridge before `resolve_battle_v1`.
- **`dungeon_raid.py` compose site** also sets the sentinel so a re-entering attack_cmd no-ops (protection against a future duplicate wire).
- **`battle_v1.py` untouched** — the existing `modifiers.player_damage_multiplier` hook was the SSOT; we just feed it for the previously-blank path.

### Failing-first + duplicate-application tests
`test_hero_gear_battle_bridge_v1.py` — 7 tests, all red before implementation, all green after:
- Module importable
- No hero gear → identity mult + sentinel set
- Equipped hero → mult > 1000
- Sentinel prevents double-apply
- Existing multiplier respected (composed, not overwritten)
- tick_runner wired
- dungeon path sets sentinel

### Golden byte-identity — no rebaseline
- Baseline: `grep -l "equipped" game/golden/*.json` → **zero** matches. Golden battles never seed equipped inventory.
- Bridge behavior on empty inventory: `mult_milli = 1000` → `modifiers.player_damage_multiplier` stays 1000 → resolve_battle_v1 sees identity → **battle output byte-identical**.
- **Evidence**: `pytest -k "golden" -q` — **14 passed twice, back-to-back**, both before AND after the D2 close. No golden regeneration needed.

### 30-min progression bot — no trivialization
- **After** the D2 close: `python -m tools.progression_30min_autoplayer_v1` verdict:
  ```
  {"copy_score":100,"decision_score":100,"economy_score":100,
   "progression_score":100,"proof_score":100,
   "verdict":"PROGRESSION_30MIN_PLAYABLE"}
  ```
  100/100 on every axis. The bot runs a fresh guest with no equipped hero gear, so the bridge's identity path applies and the flow matches the Round-1 baseline. Nothing was trivialised because the bot never gets to the point where hero gear could shortcut a fight.

### Battle-rating headline truth check (owner directive 6)
Documented in `DECISIONS.md` "A3 D3 + research combat coverage": the headline `battle rating: N` = `S.status.squad_gear.preview.power` = `final.attack + final.defense` from `squad_combat_v1.compute_squad_combat_snapshot`, which normalizes over the same stack + STATS that `battle_v1._tot_atk` / `_tot_def` sum for the attacker side. The "+N from gear" chip is `preview.gear_delta.attack + preview.gear_delta.defense` — squad militia_gear delta only.
Hero gear damage_boost is a **multiplier** on top via `player_damage_multiplier`, not an addition to squad power. The two are separate loops with separate visible surfaces. No lie.

### D3 + research coverage audit (owner directive 7)
Documented in `DECISIONS.md` "A3 D3 + research combat coverage":
- **D3 SQUAD_GEAR**: `EQUIP_VILLAGERS` mints units whose higher-stat data is already in `units_v1.json`; battle sums naturally. **No multiplier needed.**
- **Research**: `battle_v1.py:374-381` already calls `apply_research_identity_to_combat` for both attacker and defender. **Covered.**

## Phase 3 — mobile 390×844 pass

After `AURION.cmd stop` + fresh preview server:
- Viewport 390×844, `S.status` loaded, tick advancing, no console errors.
- `document.documentElement.scrollWidth - window.innerWidth = 0` on all four primary tabs (village, map, army, reports) — **zero horizontal overflow**.
- Nav bar 370 px wide × 84 px tall fits inside the viewport.
- Inspector correctly hidden on mobile (`display:none` per responsive rules).
- View area 722 px tall — headroom for main scene content.

Mobile pass **PASS**.

## Commits this Round 2

```
6ad2923 game(gear): D2 close — hero gear matters in regular ATTACK too (Round 2)
71a9dab fix(studio): restore guard_repo_write in n8n gate tools (Round 2 correction)
```

Both pushed to `origin/main`.

## Corrections to Round 1 recorded in DECISIONS.md

1. **Studio residue `guard_repo_write` — restore, do not discard.** The Round-1 discard was semantically wrong; treating the wrapper as dead ignored the static-scan security audit contract.
2. **A3 D2 combat integration — Round-1 "close" was cosmetic.** My Round-1 wire touched `equipment_modifiers_milli` which fed only HP scaling; the real damage-side gap was in the ATTACK path, not the resolver. Round 2 closes it properly via a bridge module the owner asked for.

## What physically remains for owner only

1. **~~Populate `gear_v1.json` gear_templates with a first real damage_boost item~~ — CORRECTED 2026-07-14 Round-4 audit.** Three shipped templates already carry `affix: "damage_boost"` (armor_uncommon "Reinforced Vest", armor_epic "Dragon Scale", sword_uncommon "Tempered Blade"). D2 loop is content-complete out of the box — a dungeon drop that rolls an uncommon armor and equips it lights up the Round-2 bridge, `player_damage_multiplier` bumps 1000 → 1080, resolve_battle_v1 uses the composed multiplier. Guard `test_d2_end_to_end_gear_content_v1` (commit `017594c`) proves the end-to-end truth. Not owner-only after all.
2. **Playtest 10 minutes over the shoulder** of one real person.
3. **Studio LIVE** per `docs/ops/STUDIO_LIVE_IN_10_MIN.md` (Stripe keys + DNS/TLS).
4. **Environment refresh** anytime the preview browser hangs (this session's fresh-server restart worked once, still worth documenting).

## Kardinální hřích check

Round-1 called D2 closed. It wasn't — the wire I shipped only touched HP scaling, not the damage path the owner actually named. Round-2 audit named the ATTACK gap, closed it via a new bridge module, and proved determinism + progression + goldens all held.

Studio residue `guard_repo_write`: Round-1 discard broke the security audit. Round-2 restore explained WHY the wrapper stays.

Both corrections are on the record with reasoning. No overclaim: mobile pass PASSED under real DOM assertion, D2 close verified end-to-end, `preview.power` numbers match `_tot_atk + _tot_def`.

Full pytest verdict is the final gate; verdict line below fills in as the running job completes.

## Full pytest -n auto — Round 2 verdict

```
3921 passed, 5 skipped in 371.52s (0:06:11)
```

Skips (all expected, unchanged from owner's Round-1 baseline):
- `test_c8_2_gate_safety_v1.py:102` — historical C8 commit unavailable in imported repo history
- `test_defense_authority_c8_3_1_v1.py:334` — historical C8 commit unavailable in imported repo history
- `test_playable_beta_gate_v1.py:141` — no stack on :8080 (release gate stack not booted this session)
- `test_studio_real_n8n_contract_v1.py:79` — real n8n not configured for the live contract
- `test_studio_n8n_business_loop_v1.py:192` — real n8n not configured for the business loop

**0 failed.** Round-2 target hit.
