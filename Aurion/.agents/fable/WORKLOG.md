# WORKLOG — D1.3.1 Tier-Two World Migration

- **commit:** `e194424` fix(content): make tier-two world migration authoritative
- **verification:** 40 targeted + 11 writer parity; DEPTH_LOOP_AUTHORITY_PASS; DEPTH_LOOP_CAUSAL_PASS

# WORKLOG — D2 Hero Gear Player Loop (in progress)

- **baseline:** e194424; uncommitted worktree
- **landed:** hero_gear_state/combat/projection_v1; dungeon_raid hook; gear_panel.js + army hook; authority + damage tests; d2_gear_browser_gate (partial)
- **blockers:** onclick XSS; SALVAGE dual-store; crash recovery; combat cap/fail-closed; byte parity; projection gaps; 3-VP browser; reviewer


- C8.1.1 `05a8269` result-parity TRAIN projection; C8.2 `2065811` retaliation decision UI; C8.3.x `1b6b83e`/`298cc35`/`c2c9ea6` authoritative recovery. All defense gates PASS.

# WORKLOG — D1.2.1 Expedition Exactly-Once + Read-Only Dungeon API

- **commits:** `52a7b24` fix(expedition) guard all resolved side effects exactly once; `ea70930` fix(api) make dungeon run reads non-mutating; `c300bec` test(depth) doc/gate update
- **failing-first:** 5/6 dominance-guard tests red (dominance replay dup, unbounded history); 5/5 readonly-GET tests red (GET consumed key, created runs, read_status_summary rewrote items.json)
- **fixes:** one identity guard (stats+counted+optional dominance, bounded 2000); read_dungeon_run/get_or_create_dungeon_run split, GET route direct-reads only
- **incidents fixed en route:** local get_tile import shadowed module name (UnboundLocalError in dungeons/state); write_text CRLF rewrite of dungeon_raid.py normalized back to LF
- **verification:** causal gate PASS ×2 identical (2 defects remain, content-only); 31-test sweep green; call sites: apply→get_or_create (command), service GET→read (only two)
- **staging proof:** service.py 4 worktree hunks → 1 staged (dungeon_run route); owner mafia/navigator/questline hunks untouched

# WORKLOG — D1.2 Expedition Reward and Dungeon Key Atomicity

- **commits:** `77943c1` fix(expedition) apply resolved rewards exactly once; `24f3d77` fix(dungeon) validate squad before consuming key; `6ad753e` test(depth) prove onboarding and keyed raid atomicity
- **files:** game/mvp/tick_runner.py (passthrough removal, emitter fix, handler rework, raid rejection contract), game/mvp/dungeon_raid.py (validate_raid_squad preflight, key wrap, dedup removal), tests/test_expedition_resolved_applies_rewards_v1.py (5), tests/test_dungeon_key_atomicity_v1.py (5), causal gate rewrite, DEPTH_LOOP_V1.md
- **failing-first:** 4/5 expedition tests + 4/5 atomicity tests red before fixes
- **result:** T1 onboarding loop live (first expedition → key/dungeon_t1 once → keyed tier-1 → sword_uncommon deterministic; 25 cmds/35 ticks/1 expedition); rejected raids never burn keys; one key can't open two dungeons same tick; rejections emit COMMAND_REJECTED without exception text
- **verification:** causal gate PASS ×2 identical, authority gate PASS, 31-test sweep green (incl. golden baseline)
- **staging:** tick_runner owner hunks (fog/_aff) filtered out via git apply --cached both commits

# WORKLOG — D1.1 Causal Expedition-to-Gear Proof

- **commit:** `a520f49` — tools/depth_loop_causal_gate_v1.py, tests/test_depth_loop_causal_path_v1.py, docs/product/DEPTH_LOOP_V1.md (rewritten, evidence-accurate)
- **verdict:** DEPTH_LOOP_CAUSAL_PASS ×3 identical; D1 claim corrected (authority gate ≠ causal loop)
- **causal chain:** ruins_07 run#4 → key/dungeon_t3 → t3 cave key-consumed-once → TRAIN-only 40 militia clear → helmet_epic (precomputed identity match) → equip/salvage exactly-once
- **cost:** 46 cmds / 72 ticks / 5 expeditions / 40 militia (8 lost) / no buildings beyond hq
- **defects reported (not fixed):** dead EXPEDITION_RESOLVED handler (t1-key famine), no tier-2 dungeons (t2 key dead end), key burned on rejected raid (validation order), legendary/mythic no-drop rolls
- **fixtures split:** causal gate = config flags only; troop-injection + squad-item seeding remain only in authority gate + unit test
- **verification:** 34 targeted tests pass; both gates PASS

# WORKLOG — D1 Canonical Depth Loop

- **files:** tools/depth_loop_gate_v1.py, tests/test_depth_loop_golden_path_v1.py, docs/product/DEPTH_LOOP_V1.md (all new; no production code changed)
- **golden path proven:** REGISTER→HERO_CREATE→EXPEDITION_SEND(tutorial_keyrun)→ticks→ARRIVED→START→CHOOSE×N→RESOLVED (mints book/basic + key/dungeon_t2 into items.json, hero xp)→CLAIM once; then DUNGEON_RAID tier-1 clear→HERO_GEAR(inventory.json)→EQUIP_GEAR (status projection delta)→UNEQUIP→SALVAGE (burn once, rare_shard×1 once).
- **value delta:** 3 expeditions → hero level 1→2, str 2→3 (feeds expedition roll DCs).
- **exactly-once proven:** dup send/choose-replay/claim/equip/salvage(same tx + new tx); equipped-salvage, foreign-salvage, squad-salvage all rejected; extra ticks re-mint nothing.
- **verification:** gate DEPTH_LOOP_AUTHORITY_PASS ×3 runs; new test 1 pass; targeted existing 48 pass (17 salvage, 13 expedition/dungeon/hero, 18 gear-law/squad).
- **missing bridge (product):** gear feeds no combat formula (battle_v1 equipment_modifiers_milli hardcoded identity); no gear UI; two disjoint equip systems. Documented in docs/product/DEPTH_LOOP_V1.md.
- **commit:** `5da1b38` test(depth): establish canonical expedition gear loop (3 new files only; TEST_MANIFEST regen reverted — would embed owner-dirty tests; pre-existing guard failure recorded in STATE)
