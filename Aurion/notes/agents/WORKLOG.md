<!-- MIRROR — auto-copied from .agents/fable/WORKLOG.md — DO NOT EDIT HERE, edit the source. This mirror is regenerated at the end of every round. -->
<!-- Source of truth: Aurion/.agents/fable/WORKLOG.md (gitignored) -->

# WORKLOG

> **Covers:** per-commit verification records — what was tested, staging proof for shared
> files, live-verify evidence. Append-only, oldest first. Session narrative → `STATE.md`.

## Inspector Production Hint Regression Lock — 2026-07-11

- **commit:** `5a4e6bc` test(village): lock inspector per-building production hint contract
- **brief:** autonomous loop session; STATE.md's two listed priorities (craft→equip UI, SCOUT/RESEARCH_COMPLETED quest gating) both turned out already shipped (`71d9d9f` 2026-07-08; `quests_v1.py` + `tutorial_questline_vs1.json`) — docs were 3 days stale. Checked `docs/product/BACKEND_FRONTEND_GAP.md` (tracked doc) for `claim_suggestion` and per-building production surfacing — both already wired too (`compute_production_breakdown` in `production_engine.py`, `inspectorEffectHint` in `village.js`). Real gap found: `inspectorEffectHint` had zero test coverage despite its own comment documenting a historical bug (leaked literal `{n}` + English resource name to players).
- **changes:** `tests/test_inspector_effect_hint_v1.py` (new, static-source contract test, same `_fn_body` brace-matching pattern as `test_equip_identity_readable_v1.py`) — locks the field→resource map, the i18n-template render path (not raw interpolation), warehouse/barracks/hq hint branches, and en/cs i18n parity for the 4 keys. No production code changed.
- **verification:** dev lane green before (912 passed/2 skipped) → targeted `test_inspector_effect_hint_v1.py` + `test_test_manifest_v1.py` green after (7/7).
- **staging proof:** 2 explicit paths (`tests/test_inspector_effect_hint_v1.py`, `tests/TEST_MANIFEST.json`); no other dirty worktree file touched (hero_gear_economy_v1.py/test_hero_gear_crash_recovery_v1.py = phantom CRLF; studio_n8n gate files = someone else's in-progress diff; report json churn = unrelated).
- **manifest regen note:** first regen attempt looked like it corrupted 27 unrelated docstrings (em-dash → mojibake); traced to a bug in my own diagnostic script (`subprocess.run(text=True)` decodes as cp1252 on this machine) — the manifest tool and the regenerated file were correct all along. Re-verified via a proper UTF-8 structural JSON diff before staging: 0 unrelated changes.
- **doc corrections (same session, gitignored `.agents/` files only, not committed):** `STATE.md`, `UX_BACKLOG.md`, `VISION_LEDGER.md` "priority next" sections struck through and marked done with evidence; `LOOP-STATE.md` created per the autonomous-loop protocol.
- **unpushed:** this commit is on `main`, not yet pushed — owner: `git push origin main`.

# WORKLOG — Research Locked Screen (audit #16/#33) — 2026-07-09

- **commit:** `6c2599c` ui(game): research locked screen shows one build-lab cta — dev lane 783 passed / 0 failed
- **brief:** audit „největší UI dluh": research bez labu = šedá zeď 10+ zámků. Nahrazeno soustředěným locked hero.
- **changes:** research.js `researchLockedHtml(rs)` (3 teaser unlocky z surface.catalog + jeden zlatý CTA) + `!rs.has_lab&&!rs.research_active` větev v renderResearchPanel vrací PŘED tree renderem; CTA → switchTab('village') + selectBuildingPlot('workshop') (lab = workshop budova, stejný build entry jako renderLabSlotPreview); i18n research.lockedTitle/lockedLead/lockedUnlocksLabel/buildLabCta (en+cs); aurion-shell.css .research-locked* hero styl; lane glob.
- **failing-first:** 4/4 red; test _fn_body helper přepsán (brace-matching se lámal na template literálech → řez mezi deklaracemi funkcí).
- **guards zachovány:** test_research_hall_v1, test_implementation_todo_v4/v6 (village-research-panel id/testid + research-tree-rows string zůstávají v souboru).
- **verification:** 33/33 targeted; live 8099 (fresh guest, entry funnel skip): locked hero „Research locked" + [⚙️ Industry I, 📦 Logistics I, 📦 Scouts] + „🔬 Build Research Lab", žádná grey wall; CTA → village + workshop plot vybrán; CS „Výzkum zamčen / Postavit laboratoř"; konzole čistá. Dev lane: (výsledek po doběhnutí).
- **preview pozn.:** entry funnel overlay blokuje boot dokud se neklikne Skip; preview_click nedoručuje DOM click (ověřeno i dřív) → nutná JS dispatch/startFreshSession.

# WORKLOG — Full-Suite Fallout Fix (4 fails po audit slices) — 2026-07-09

- **commit:** `8a6dfec` fix(ui): align smoke and guards with fail-closed contract — plná sada po regen manifestu green (zbylé 4 fails měly jedinou příčinu: stale TEST_MANIFEST po editu test_human_clarity; test_test_manifest + closed_alpha_gate + opus_verdict 19/19)
- **brief:** Radek pustil plnou sadu (3495 testů) → 4 fails, všechny následky mých slices. Dev lane je nekryla (běží jen glob výběr).
- **fixes:** (1) curl_player_loop_smoke_v1 scoutoval bez scoutů → poctivá cesta jako golden gate: scout_fail_closed (400 no_scouts) → train scout ×2 → scout accepted; non-dev-tick větev polluje troops.scout. (2) player_feed_v1 `except…pass` (zakázaný vzor v game/) → typové kontroly bez výjimky. (3) flowPrimaryAction zhuštěn — test_map_combat_loop_v705 chce `a.primary||a.recommended` v prvních 400 znacích (přísnější než 500 u v699 guardu). (4) test_human_clarity_v709 `startsWith("build_")` guard zamykal staré skrývání claim linku — rozhodnutí změněné auditem (P0 #5), guard přepsán na nový kontrakt s odkazem na test_active_orders_hierarchy_v1.
- **verification:** 34/34 targeted (všechny 4 spadlé soubory + sousední guardy); live 8099: primary=build_farm, claim jen link, konzole čistá; plná sada `-n auto`: (výsledek po doběhnutí).

# WORKLOG — Report Same-Target Actions (audit #15/#39) — 2026-07-09

- **commit:** `c0844ab` ui(game): report cards close the loop on the same target — dev lane 779 passed / 0 failed
- **brief:** audit: report next_action nebyl target-specific; „Open map" fallback fakoval target akci; feed battle item neměl koordináty vůbec (headline jen „at npc_village_0").
- **changes:** player_feed_v1 battle item + `target:{village_id,x,y}` (resolve z villages, read-time projekce, golden-safe); reports.js: reportCtaHtml bez fake fallbacku (žádný act → žádné tlačítko), reportTargetActionsHtml (Raid again → openAttackModal, Scout again → doScout, Open target → switchTab+centerMapOnTile; gated na reálné koordináty), viewModel preferuje it.target před regex-parsováním; i18n report.action.raid_again/scout_again/open_target (en+cs); play.css řádek; lane glob.
- **failing-first:** 4/4 + 2/2 red (dva kroky: UI kontrakty, pak backend coords po runtime nálezu).
- **verification:** 11/11 targeted + 194 report-testů (celý -k report subset) green; live 8099 (restart backendu, čerstvý guest, reálný raid → defeat card): target row s (5,0), Open target → mapa vycentrovaná na 5,0, Raid again → attack modal „Ironfang Marauders (5|0)", konzole čistá. Dev lane: (výsledek po doběhnutí).

# WORKLOG — Train Buttons Cost + Time (audit #14) — 2026-07-09

- **commit:** `f07c63c` ui(game): show unit cost and time on train buttons
- **changes:** status_cli `_unit_economy_projection()` (cost n=1 + flat batch duration z unit_economy SSOT, read-time projekce → golden-safe); army.js roster cost line pod Train tlačítky (testid army-train-cost-<unit>); i18n army.trainCostLine (en+cs); lane glob.
- **honesty:** militia má v SSOT cenu 0 → řádek se poctivě nerenderuje (žádná fake čísla). Duration je per batch (flat), ne per unit — copy říká "trains in {n} ticks".
- **failing-first:** 3/3 red; parity test zamyká status.unit_economy na unit_train_cost/duration.
- **verification:** 10/10 targeted (vč. action_preview parity); live 8099 po restartu backendu: scout „Per unit: 20 Food · 30 Wood · trains in 2 ticks"; finální kumulativní dev lane viz níže.
- **staging proof:** 8 explicitních cest; i18n hunk oddělen od hierarchy slice relokací klíče k army.* sekci.

# WORKLOG — Active Orders Outrank Optional Rewards (audit P0 #5 + #44) — 2026-07-09

- **commit:** `afcaaa7` ui(game): active orders outrank optional rewards (i18n stageováno filtrovaným patchem — jen orders.* hunky; staging proof: git apply --cached)
- **brief:** audit: „Claim reward nesmí dominovat nad strategickými akcemi" + „No active orders — everything's idle je moc pasivní".
- **changes:** shell.js flowPrimaryAction — claim_reward nikdy nepřebije enabled strategickou akci s api (v KAŽDÉ fázi, ne jen phaseSkipsClaimReward seznam); taskmaster_dock.js — taskmasterShouldShowClaimSecondary byla mrtvá větev (unconditional return false) + suppressor skrýval claim link přesně když existovalo strategické CTA → teď claim viditelný jako malý task-claim-link kdykoli není sám CTA; active_orders.js — empty state „Nic neběží. Začni: [Stavět][Cvičit][Průzkum]" (data-ao-go → switchTab village/army/map); i18n orders.emptyLead/startBuild/startTrain/startScout (en+cs); play.css .ao-empty-actions; lane glob přidán.
- **failing-first:** 5/5 red (první assert zpřísněn — substring matchoval existující fázový filtr).
- **guard adaptation:** test_single_primary_cta_v699 hlídá `a.primary||a.recommended` v prvních 500 znacích flowPrimaryAction — komentář zkrácen, guard nezměněn.
- **verification:** hierarchy 5/5 + CTA guardy + session flow + manifest = 19/19; live 8099: gold CTA „Build Farm (Lv 1)" zatímco claim_reward available → claim jen 🎁 link; empty orders ukazují 3 tlačítka, klik Train → army tab; konzole čistá. Dev lane výsledek: (viz níže po doběhnutí).

# WORKLOG — Bottom Nav More Menu (audit P0 #4) — 2026-07-09

- **commit:** `75cf03a` ui(game): reduce bottom nav to five primary entries
- **brief:** audit verdicts 6+18–22: nav měl 9 vstupů; Travian core = Village|Map|Army|Reports + More. Quests/Market/Expedition/Research/Kingdom → sklopené More menu.
- **key decision:** menu kontejner UVNITŘ #tabs (app.js click delegace je na #tabs; přesun ven by odpojil data-modal/data-tab wiring). Tlačítka drží id/testids → surfacing guardy (expedition/research hall, Radkem schválené 2026-07-08) zůstávají zelené — vstupy jsou dál dosažitelné, jen míň prominentní.
- **files:** play.html (nav blok + script include), js/nav_more.js (new), play.css (.nav-more-menu, .ui-ic-tab-more), js/quests.js (badge mirror hook), i18n/en.js+cs.js (tab.more), tests/test_bottom_nav_more_v1.py (new, 7).
- **failing-first:** 6/6 red (po opravě markeru: `ui` marker = Playwright lane, deselect bez --run-ui; statické kontrakty jen `product`).
- **verification:** nav testy + hall guardy 20/20; layout test 14/14; i18n parity lane 70 passed; live verify 8099: 5 primárních vstupů viditelných, menu skryté s 5 položkami, klik-toggle + aria-expanded, klik na Research přepne tab a zavře menu, ESC + klik mimo zavírá, More badge zrcadlí qBadge ("1"), mobil 375px bez h-overflow, menu ve viewportu, konzole čistá; otevřené menu přežije ticker refresh (DOM node stabilní). Pozn.: preview_click nástroj nedoručoval DOM click (ověřeno čítačem + elementFromPoint hit-testem — DOM v pořádku); interakce ověřeny plnou mouse-event simulací.
- **feel flag pro Radka:** rozložení navu je feel změna — spusť `AURION.cmd play` a zkontroluj, jestli More menu sedí (hlavně na mobilu, kde se nav dřív lámal do dvou řad).
- **lane-coverage oprava (obou slices):** run_dev_tests_v1 vybírá testy explicitními globy — test_quick_action_preflight_v1 ani test_bottom_nav_more_v1 žádný nematchoval, takže „dev lane 751 passed" z preflight slice NEZAHRNOVALA nové testy (běžely jen cíleně). Přidány oba do _DEV_GLOBS; lane znovu spuštěna s nimi (výsledek níže).

# WORKLOG — Quick Action Preflight (fail closed before queue) — 2026-07-09

- **commit:** `265fa2b` game(ui): fail closed impossible quick actions before queue (local only — push denied by session permissions; owner pushes)
- **staging proof:** 9 explicit paths staged; owner hunks untouched (hero_gear_economy_v1.py, test_hero_gear_crash_recovery_v1.py, studio n8n gates, bot reports, CLAUDE.md, root MD files); no shared-file hunk filtering needed — none of my files were dirty at session start.
- **dev lane #2 (after JS edits):** 751 passed, 0 failed, 7 pre-existing env skips.
- **brief:** owner-forwarded UI/runtime audit P0: quick/train+scout+raid answered 200 for commands the next tick rejected (barracks_required/food_deficit/no_scouts/not_enough_troops) — "klik → success → silent reject ve feedu".
- **files:** clients/game_api/quick_preflight.py (new; mirrors tick rules, raises WriterError), quick_actions_route.py (per-branch run_preflight inside write_command try → shared 400+LAR branch), aurion_web/js/shell.js apiPost (reason_code → i18n reject.*), aurion_web/js/api.js rejectReasonLabel (code prefix/suffix + human passthrough), tools/play_html_golden_loop_gate_v1.py (honest scout path: fail-closed proof → barracks → train scout → scout), tests/test_quick_action_preflight_v1.py (8 tests), test_play_html_command_contracts_v1.py (fixture grants scouts; coords contract preserved), DEV_MAP.md, TEST_MANIFEST regen.
- **failing-first:** 5/8 preflight tests red before implementation (3 happy-path green = harness honest).
- **contract change (intentional, per owner brief):** test_scout_body_coords_ok fixture now grants scouts — original decision preserved (coords from body, 400 never 500), new decision recorded (no scouts home → immediate 400 no_scouts, not queued). Golden loop gate scout step previously asserted a FALSE accept (scout was tick-rejected no_scouts, no scout report ever asserted); gate now proves fail-closed + the real path.
- **rule authority note:** engine (KROK 46) allows militia WITHOUT barracks; army.js disables all training without barracks (stricter UI). Preflight mirrors the ENGINE. UI-vs-engine militia rule left for Radek (feel/design call) — flagged in the session summary.
- **verification:** preflight 8/8; contract+guards 27/27; golden loop gate ×2 PASS (honest path); dev lane #1 751 passed/0 failed (pre-JS-edit); dev lane #2 after JS edits: see below; live verify on 8099 (fresh guest, 0 scouts): UI guard blocks click client-side (no request), direct apiPost → immediate 400, toast copy "no scouts available" via i18n, console clean, only intentional 400s in network.
- **manifest note:** committed manifest was stale for 28 clean test files (past sessions committed tests without regen); regen embeds NO owner-dirty state (owner-modified test_hero_gear_crash_recovery_v1 entry unchanged) — verified via semantic old-vs-new diff before staging.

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

# WORKLOG — Nav Tabs Are Buttons (audit #17/#47) — 2026-07-09

- **commit:** `1d4ce37` ui(game): make primary nav tabs real buttons — dev lane 787 passed / 0 failed
- **brief:** audit #17/#47: 4 primární taby byly <div data-tab> — bez keyboard fokusu, bez Enter/Space, bez button semantiky pro AT.
- **changes:** play.html #tabs — Village/Map/Army/Reports z <div> na <button type="button" class="tab"> (More button + sekundární vstupy už buttony byly); play.css base .tab přidán appearance:none + font-family:inherit + text-align:left (reset native button chrome, nulově-rizikový — všechny visual props explicitní).
- **failing-first:** 4/4 red; oprava test bugu: negativní slice index u prvního tabu (data-tab<120) se wrapoval na konec stringu → clamp max(0,i-120).
- **guards zachovány:** tab HTML guardy (test_first_session_autoplayer, test_play_html_travian_like_first_screen, test_travian_core_wiring_v699, test_playable_beta_gate) hlídají atribut data-tab, ne tag → zelené.
- **verification:** 4/4 targeted + 4 guardy; live 8099: všechny 4 taby BUTTON+type=button+focusable, klik army→army tab, reports fokus+Enter→reports, appearance:none, Georgia font, aktivní=gold gradient/gold text vs neaktivní=panel/tlumený (identická grammar jako div), konzole čistá. Dev lane: (výsledek po doběhnutí).
- **follow-up (neuděláno, flagged):** plný ARIA tablist/tab/tabpanel pattern (role+aria-selected+tabpanel wiring) — větší change, vlastní rizika; button konverze je high-value/low-risk jádro.

# WORKLOG — Map Filter Counts (audit #22) — 2026-07-09

- **commit:** `660c57d` ui(game): map filter chips carry live counts — dev lane 790 passed / 0 failed
- **brief:** audit #22: map filter bar vypadal jako debug toggle strip bez signálu; přidán per-filtr count.
- **changes:** world.js mapFilterCount(k) — per-kategorie count z S.map.tiles, mine = occupied_by===village_id (zrcadlí tileMatchesMapFilter + paint loop); renderMapFilterBar renderuje label+count spany (testid map-filter-count-<k>); aurion-shell.css .map-filter-count chip.
- **failing-first:** 3/3 red.
- **honesty:** count = VIDITELNÉ dlaždice kategorie; owned=0 když domácí dlaždice mimo viewport (ověřeno live: home (-1,0) není v 49-dlaždicovém viewportu) — count věrně odráží co filtr dělá, nefabrikuje. Pozn.: existující owned filtr používá occupied_by (ne owned_by_current_player) — pokud Radek chce domácí vesnici v owned, je to samostatný behavior fix tileMatchesMapFilter, ne count slice.
- **verification:** 3/3 targeted; live 8099: All 49 / NPC 3 / Dungeon 1 / enemies+owned+oasis+fog 0, cross-check proti S.map.tiles sedí (NPC 3, fog 0), konzole čistá. Dev lane + full suite: (výsledek po doběhnutí).

# WORKLOG — Quick Preflight v2: No Village (review Task 1) — 2026-07-09

- **commit:** `089b9e9` game(api): fail closed quick actions without owned village — dev lane 793/0 (1 manifest-lag fail, regen green)
- **brief:** reviewer P0: quick/scout bez owned village se queueoval (tick pak reject no_village); train/raid vracely 400 bez last_action_reportu; player_flow nabízel target_scout i bez vesnice (deck se staví z NPC campů nezávisle na vlastnictví — ověřeno failing testem).
- **changes:** quick_preflight.py — preflight_scout(None) → raise no_village; nový preflight_owned_village (missing_village/missing_player_village přes WriterError → 400 + LAR); route train/raid — early-return 400 bez LAR nahrazen preflight raisem (error kódy zachovány; pořadí: crid check první — jednotné); player_flow_v1 — top_target gated na has_village (invariant „never recommend an action the backend would immediately reject").
- **failing-first:** 4/4 red (scout/train/raid no-village + player_flow acceptance).
- **verification:** preflight 12/12 + contracts + flow guardy = 41/41; dev lane: (po doběhnutí).

# WORKLOG — Merge Parallel Session (review Task 2) — 2026-07-09

- **commit:** `b9084f8` merge: prototype labels cleanup from parallel session (9d345cf z worktree branch claude/cranky-mahavira-392e4c)
- **why merge not redo:** reviewer P0 hlasil Magic: deferred + (V1)/(V3) stale visible — protoze commit druhe session nebyl mergnuty; redo by vytvoril garantovany konflikt.
- **conflict:** jen tests/TEST_MANIFEST.json (jednoradkovy JSON, oba regenerovaly) — vyreseno deterministickym regenem po merge. i18n/army.js/combat.js auto-merge cisty.
- **verification:** oba sety guardu koexistuji 43/43 (player_copy_guard + portal_funnel + preflight + hierarchy + train costs + human_clarity + manifest); i18n parity 76; live 8099 post-merge: deferred=false, (V1)/(V3)=false, magic chip=false; post-merge dev lane: (po dobehnuti).

# WORKLOG — More Menu Visibility (reviewer P0 #4) — 2026-07-09

- **commit:** `ca15754` ui(game): more menu respects suppress_ui and ui_hide — dev lane 804/0 (3 browser-gate fails = stale gaty, oprava zvlast)
- **brief:** More menu ukazoval vsechny sekundarni systemy vcetne potlacenych: content_arc.suppress_ui (Act 1: market/alliance/season_meta) + vertical_slice.ui_hide.research.
- **changes:** nav_more.js navMoreApplyVisibility() — Market skryt pri "market", Kingdom pri "alliance"/"season_meta", Research pres existujici vsUiHidden("research") (vc. first_combat escape — po prvnim boji se Research sam vrati); display-only (buttony zustavaji v DOM, surfacing guardy zelene); re-apply pri kazdem refresh pres navMoreSyncBadge hook (quests.js uz vola).
- **failing-first:** 4/4 red.
- **verification:** 24/24 targeted (visibility + nav + hall guardy); live 8099 fresh guest Act 1: Market/Kingdom/Research hidden, Quests/Expedition visible, suppress=[market,alliance,season_meta] potvrzen ze statusu, konzole cista. Dev lane: (po dobehnuti).

# WORKLOG — Browser Gates Reactivated (review Task 3) — 2026-07-09

- **commit:** (pending) fix(gate): browser gates skip the entry funnel
- **context:** Radek nainstaloval Playwright/Chromium — 3 browser gaty (play_html_click_loop, golden_loop_browser, open_beta_browser) se poprve na tomto stroji SPUSTILY misto skipu a vsechny FAILovaly.
- **diagnoza (ne moje regrese):** gaty rezly za skipem — nezn aji F20 entry funnel overlay (entry-skip), ktery blokuje boot; res-wood HUD se renderuje az po bootu → hud_rendered + vsechny navazujici kroky fail. res-wood testid EXISTUJE (runtime, coach.js renderTop:27) — prvotni hypoteza o prejmenovani vyvracena grepem runtime kodu.
- **fix (3 casti):** (1) obe kopie _ensure_village_or_spawn klikaji entry-skip; (2) VSECHNY tri gaty cekaly na res-wood HUD PRED odblokovanim bootu -> ensure presunut pred prvni HUD wait (play_html: pred hud_rendered; golden: pred village_ready; open_beta: pred wait_for_selector v goto bloku); (3) open_beta v693_build_queue_dock hledal stary build-queue-dock konsolidovany do Active Orders (3380b49) -> krok uznava nastupce (data-testid=active-orders), intent zachovan.
- **guard:** test_gate_entry_boot_order_v1 (4) — entry-skip handling + poradi ensure<HUD-wait ve vsech trech gate; POZOR prejmenovan z test_browser_gate_* (conftest deselectuje soubory s "browser" v nazvu bez --run-ui — guard by nikdy nebezel v denni lane).
- **commit:** `b10086a` fix(gate): browser gates boot through the entry funnel
- **verification:** vsechny 3 gaty PASS pod --run-ui (open_beta 30/30 kroku primym behem i pytestem). RESIDUE: p4_fields_readable flake 1x (timeout na village stage wait, na rerun i primem behu green — timing-sensitive; sledovat). ConnectionAbortedError v logu = pre-existing proxy sum pri zavirani browseru.

# WORKLOG — VS1 Closure v709: Slice 4 browser + Slice 6 duplicate TRAIN — 2026-07-09

- **audit (Phase 0):** baseline gaty vsechny PASS pred implementaci (compileall, freeze_manifest --verify, tests_manifest verify, game_selfcheck, GAME_LOOP_GATE 9/9, DEPTH_LOOP_CAUSAL, dev lane 807/0, 3 browser gaty). Prototype stringy v i18n hodnotach: 0 (jediny nalez portal.onboard.comingSoon — portal, pravdiva hodnota). Slices 1/2/3/5 uz zavrene predchozimi commity.
- **Slice 4 commit:** `9e8616e` test(ui): verify report same-target actions in a real browser — Chromium klik: Open target centruje (5,0), Raid again otevre attack modal STEJNYCH coords BEZ auto-send (ATTACK count v commands.jsonl nezmenen), cancel OK. Boot pres sdilene gate helpery (entry funnel + onboard overlay), tiky pres /api/game/dev/tick. 1 passed 14s pod --run-ui.
- **Slice 6 commit:** `6c21482` game(train): remove duplicate train validation branch — dev lane 814/0; monolith -67 radku
- **Slice 6 postup:** testy PRED zasahem — test_train_validation_v1 (6: militia accepted+event once, scout bez barracks reject, food_deficit reject, queue_full reject, amount_cap reject, cost paid exactly once s kontrolnim tickem na zmereni produkce) — 6/6 green pred zmenou. Pak odstranen guard-only duplikat (tick_runner 7265-7330, propadal do realneho bloku; stejne reject reasons i event-id offsety → behavior-preserving). Po zmene: safety net + preflight + golden loop 19/19, vsechny golden testy 14/14, GAME_LOOP_GATE 9/9, DEPTH_LOOP_CAUSAL ×2 byte-identicky.

# WORKLOG — Clarity Pass: male slices (Open target select + p4 stabilizace) — 2026-07-09

- **Slice 4 gap:** „Open target on map" centroval, ale NEVYBRAL dlazdici — hrac pristal vedle rozhodnuti. Fix: reports.js wiring po centrovani retry-selectne cil pres realny selectTile/tileAtCoords path (stejny, ktery pouziva reopenMapTileModal; 8x300ms retry protoze render mapy je async). Static test zprisen (selectTile+tileAtCoords povinne), browser test rozsiren o wait na S.sel==(5,0). Chromium: 1 passed.
- **Slice 6:** p4_fields_readable flake — stabilizer v gate (bottom sheet close + renderVillage nudge po 5s), assertion NEZMENEN. 5x consecutive PASS (~55s/run).
- **commits:** `7b0cb4f` ui(game): open target lands on the selected tile; `2e37052` test(ui): stabilize fields readability browser gate
- **final gates:** dev lane 182 files OK (814+ passed); open_beta_candidate_gate: prvni beh 11/12 (unified_product_alpha fail) = resource race pri behu hned po dev lane v jednom prikazu — unified gate samostatne UNIFIED_PRODUCT_ALPHA_PASS a candidate rerun samostatne 12/12 PASS. Neni regrese.

# WORKLOG — Defense contrast fix + 15-min browser loop — 2026-07-09/10

- **defense c8_2 (commit pending — git lock):** vsech 6 contrast kroku padalo (ratio 1.39). Root cause: material `.btn:not(.gold)` shorthand `background:...!important` (nacita se PO play-defense.css) resetuje background-color na TRANSPARENT — malovany povrch zustal parchment (gradient), ale computed base, kterou meri defenseCheckSecondaryContrast, sla do cerne. Fix CSS-only: re-assert #e6d6b8 base na vyssi specificite (body.game-play button.defense-choice-cta.defense-choice-cta-secondary). Prah i checker NEDOTCENY. Gate: 6/6 PASS ratio 10.53, C8_2_DEFENSE_BROWSER_PASS; pytest 9/9 --run-ui.
- **15-min loop gate (Slice 5, commit pending):** test_first_15min_browser_loop_v1 — cely spine klikem: village → gold CTA build → active order po ticku (queues jsou truth, ne optimisticke UI) → scout fail-closed inline (fog tile; occupied tile vede raidem) → barracks → train scout+militia (S.busy guard: mezi kliky cekat !S.busy) → scout+raid NPC → report → Open target vybere dlazdici → Raid again modal bez auto-send → 0 console errors → 7 screenshotu (tmp workdir, zadny binarni churn v repu). Behy: PASS/FAIL/PASS/PASS → merim flake rate 3x se zachycenim.
- **git lock RESOLVED:** git.exe 12180 visel 2+ h drzici 0-bajtovy index.lock; po jeho zaniku (0 git procesu + lock stale na disku) odstranen presne dle CLAUDE.md pravidla #9. Commity pak prosly.
- **commits:** `11b7660` ui(defense): restore parchment base under secondary choice ctas; `5eb2014` test(ui): add first session browser loop gate; (pending) test(ui): lock the scene context contract — Slice 1 thin verze: kontrakt zamcen na EXISTUJICI plochy (novy panel by sel proti 'mene panelu, jedno CTA'); Village REDESIGN = feel, ceka na Raduv brief.

# WORKLOG — Per-Unit Training Gate (owner RESOLVED 2026-07-09) — 2026-07-10

- **commit:** `fb82543` ui(army): per-unit training gates match the engine — dev lane OK, open_beta 2/2, 15-min gate PASS s novym pre-barracks krokem
- **owner decision:** militia trainable BEZ kasaren — UI unlock, match engine (STATE RESOLVED + DECISIONS.md). Scout: barracks>=1 (scoutUnlocked); archer: barracks>=2/research (archerUnlocked — vedome prisnejsi nez engine <1 check, ownerem potvrzeno).
- **changes:** army.js — hard lock `if(barracksLv<=0){renderArmyLocked();return}` odstranen; roster VZDY militia+archer+scout s per-unit `canTrain` (literal `b.disabled=!canTrain` zachovan pro first-screen guard); locked jednotky viditelne s inline reason (army-lock-note-<unit>, i18n unlockScoutHint/unlockArcherHint en+cs); renderArmyLocked REPURPOSED na JEDNU sdilenou unlock kartu pod rosterem (army-locked-empty + army-locked-cta zachovany; per-card duplikaty by mnozily gold CTA + stary blok mel inline onclick — pryc). Barracks MODAL ponechan (kontextovy — otevira se z postavene kasarny).
- **guard updates (owner-authorized):** test_play_html_language_consistency::test_army_locked_uses_i18n — army.lockedUntilBarracks copy tvrdila opak noveho pravidla → guard prepnut na nove klice (intent 'locked copy z i18n' zachovan). Klic lockedUntilBarracks zustava v katalozich jako orphan (hodnota nepravdiva, nikde nerenderuje) — kandidat na cleanup.
- **failing-first:** static 4/5 red; browser krok pre-barracks (militia :not([disabled]) + scout [disabled] + lock note) pridan do 15-min gate.
- **verification:** static+guardy 46/46; 15-min browser gate PASS vc. noveho kroku; dev lane + open_beta: (po dobehnuti).

# WORKLOG — v710 Village Depth: Forge identity + research unlock + crop unify — 2026-07-10

- **audit korekce reviewer briefu (overeno v kodu):** craft gate NEcte forge, cte `workshop` (squad_gear_projection workshop_ok) — a workshop UZ buildable JE (village lab slot, ebbc78a Kovarna). Nova forge budova by slepou ulicku nezavrela. SKUTECNA dira: research_surface.has_lab cetl klic `research_lab`, ktery ZADNY slot nestavi → tech tree byl trvale nedosazitelny pres UI (vc. meho 6c2599c locked hero CTA — vedl do slepe ulicky). Druha dira: jedna fyzicka budova mela TRI jmena (Forge/Research Lab/Workshop).
- **v710a (pending commit):** research_surface lab_lv = max(research_lab, workshop) — read-time projekce, golden-safe (engine RESEARCH_START building gate nikdy nemel). Failing-first 2/4 red → 4/4. Zadna zmena balance (zadna nova budova; forge/research_lab cost klice zustavaji orphan — flag cleanup).
- **v710b+c (pending commit, jeden naming slice):** JEDNO jmeno na budovu. Forge/Kovarna (owner-approved ebbc78a): 12+12 nahrad v i18n + 8+8 legacy (labSlotLabel, buildLabCta, research locked copy, flow.build_workshop „Workshop"→Forge, quest t2_research desc vc. ZDROJE tutorial_questline_vs1.json — parity test to vynutil). Crop Field/Pole: 15×4 nahrad (building.farm, onboard/spotlight/flow/rails/vs kroky, food error hlaskky „Farm/Field"→„Crop Field" — dvoji jmeno v jedne vete). farmList.* (raid targets feature, Travian pojem) ZUSTAVA. Guard testy: test_forge_identity_v1 (5), test_crop_field_identity_v1 (5) — zadny katalog nesmi rict Research Lab/Workshop/Farm(a) pro budovu.
- **verification:** forge+identity+crop+research guardy 25/25 + quest parity + player_copy; i18n lane 80 passed; freeze manifest PASS po questline zmene. Dev lane: (po dobehnuti). Zbyva: readability slice (prekryvy popisku, vybledle budovy, dvojity HQ Lv1, „25% on Food") — potrebuje live inspect.

# WORKLOG — v710d Village Readability — 2026-07-10

- **commit:** (pending) ui(village): single level label, gated tips, human worker copy
- **fixes:** (1) dvojity HQ level — name plate opakoval " Lv1" vedle lvtag "L1"; plate ted jen jmeno. (2) "25% on Food" → "{n}% of villagers work {res}" / "{n}% vesnicanu pracuje: {res}" (4 katalogy). (3) OVERLAP BUG nalezen live: parcel-tip gate (hover/sel/focus) platil jen pro .field-ring-slot — interierove budovy mely tipy VZDY viditelne → 4 tipy naraz pres sebe (auditni screen). Gate rozsiren na .village-slot (vc. mobile display:none pravidla).
- **verification:** readability testy + village guardy 23/23; live 8099: HQ plate "Headquarters" + lvtag "L1" (jedno zobrazeni), lab slot "Forge", CTA "Build Crop Field (Lv 1)", zadny "Research Lab"/"Farm" v DOM, tipsDefault 0 (bylo 4), gate opacity 0→1 na .sel overeno, mobile skryva by design; konzole cista. Dev lane: (po dobehnuti).
- **fade poznamka (feel, nemenim):** built budovy opacity 1.0/0.95 — "vybledle" nereprodukovano jako defekt; ghost styl nedostavenych je zamer (placeholder). Pokud Radek chce ghost vyraznejsi, je to jednoradkovy CSS tune.

# WORKLOG — v711 Village Consistency Debt (4 slices) — 2026-07-10

- **Slice A `8ff3937`:** claim POTVRZEN — engine cte JEN content katalog (16 budov); config kopie (10) mela NULA ctenaru → smazana, guard proti navratu. Golden baseline regen (nastroj --write): semanticky diff jen meta/content hashe, engine state byte-identicky = nula zmen chovani. POCTIVOST: regen zaroven vylecil 2 PRE-EXISTUJICI stale hashe (v710 questline + 7c1c40b reasons_v1) — baseline nebyla regenerovana od importu, plna sada by na tom byla cervena uz pred slicem (dev lane test_game_golden_baseline nevybira).
- **Slice B `178b47e`:** claim KORIGOVAN — zadny needs_rally_point reject neexistuje. Skutecne fantomy: market+rally_point jako BUDOVY v store.js (BLD+CENTER_ORDER+i18n+village hint), katalog je nezna, jediny renderer (renderCenterBuildingCards) ma NULA volajicich. Odstraneno (Market FEATURE nedotcen). Guard: kazde UI building id musi byt v katalogu. Ponechano (flag): economy_costs rally cost + action_preview vetev (engine, jen raw API); mrtva render rodina center/field cards → konsolidacni seznam.
- **Slice C `9530807`:** claim POTVRZEN — FIELD_ORDER/BLD_ORDER nabizely 2 food pole. crop_field kanonicky; farm zustava v DATECH (seedy pisou buildings.farm; bldLevel max aliasu; id==="farm" klasifikace pro legacy). Guard: presne jedno food pole v build UI. Golden loop PASS.
- **Slice D (pending commit):** claim POTVRZEN a zpresnen — engine ma PRESNE 3 hero sloty (head/body/weapon, hero_gear_state_v1); armory panel spravne, paper doll v barracks modalu mel 6 (4 fantomy cetly hero.gear.* klice ktere store nepise + gear_by_role leak squad gearu do hero dollu). Doll → 3 kanonicke sloty ze statusu inventory.equipped (stejna pravda jako armory), gear.slot* jmena; 6 orphan hero.slot* klicu × 4 katalogy smazano. Guardy s owner autoritou: v690 six-slot test → canonical three; open_beta gate >=6 → ==3. Browser: open_beta + 15-min 3/3 PASS.

# WORKLOG — Audit closeout: scroll reset + storage cap + gain flash (#45/#3/#40) — 2026-07-10

- **commit:** `ad8e653` ui(game): scene opens at top; storage cap + near-full warn; loot gain flash — na PR branch v710-v711-village-truth.
- **#45:** switchTab resetuje scroll (window + scrollingElement + .wrap.game-wrap) pri ZMENE sceny; modaly (quests/market/kingdom/alliance) scroll drzi — jsou overlay. Live overeno: .army-scene-full je realny scroller na mobile, scena se rebuildi → otevira na 0.
- **#3:** resource karta ukazuje val/CAP (res-cap, "1 200/1 500" live overeno) + res-storage-warn od 90 % (cerveny cap text + bar, title res.storageNearFull en+cs).
- **#40:** gain flash jen NAD produkci — delta > pp*ticksElapsed (state diff S._prevTopRes/S._prevTopTick, zadne API). Live: +500 loot flash ANO, plain re-render flash NE. CSS resGainFlash 1.2s jednorazova.
- **#18 quest modal:** OVERENO UZ HOTOVE (questDefaultVisible: claimable + aktualni + 2 dalsi, hotove za Show all toggle) — zadna prace.
- **verification:** failing-first 4/4 red → 4/4 green; dev lane 856 passed; manifest regen + guard 2/2; konzole cista. Finalni full sweep na ad8e653: 3581 passed, 0 failed (prvni beh flaknul 2 testy — curl smoke + battle replay, oba v izolaci i na rerunu zelene; paralelni port/workdir contention). Verdikt na PR #1 v komentarich (2557604 i ad8e653).
- **PR:** https://github.com/RadaCz/Aurion/pull/1 head = ad8e653. Zbytek auditu je vedome deferred/owner-gated (field labels #7/#8 proti zaznamenanemu rozhodnuti, CSS vrstvy #2, vizualni sjednoceni #23/24, ghost brightness, balance).

# WORKLOG — i18n orphan cleanup + merge blocker — 2026-07-10

- **MERGE BLOCKER:** Radek hlasil "mergnul jsem PR", ale GitHub API rika PR #1 open/merged:False a origin/main je porad na 95c163b — merge NEprobehl. Muj pokus o API merge zablokoval permission classifier (self-approval vlastniho PR, spravne). PR #1 musi mergnout owner rucne.
- **commit `0b1bef0`** i18n(army): retire orphan lockedUntilBarracks copy — klic mel nula ctenaru a hodnota tvrdila opak zaznamenaneho pravidla (milice bez kasaren). Odstranen ze 4 katalogu, guard test_army_locked_uses_i18n posilen (klic se nesmi vratit). Failing-first: guard red pred odstranenim. Dev lane 856 passed, parity testy zelene. Pushnuto na PR branch (head = 0b1bef0).
- **Zbyvajici flagged dluhy = owner decision, NEDELAM:** (1) mrtva render rodina renderCenterBuildingCards — guard test_center_field_split ji explicitne VYZADUJE (zaznamenane rozhodnuti o center/field splitu); odstraneni = owner unmake. (2) engine katalog ma forge + research_lab jako samostatna id BEZ UI slotu (jen raw API) a economy_costs ma rally_point cost mimo katalog — sjednoceni identity budov v enginu je behavior change (saves, goldeny) → potrebuje owner brief.

# WORKLOG — VILLAGE COMMAND CENTER v713 (6 slices) — 2026-07-10

- **Slice 1 `13e6249`** welcome-back: villageSinceLastTimeHtml prepsany — feed filtrovan podle last-seen ticku (localStorage per player, session snapshot + dismiss), incoming cerveny radek s travelEtaTicks, army out/returning, JEDNO gold Next z flow (3 chipy pryc). recommendedTitle retired, phase-B guard preanchorovan (owner-brief autorita). Live: BUILD_FINISHED radek, dismiss, hide-when-nothing overeno.
- **Slice 4 `533a860`** resource bar: cas do plna ceil((cap-val)/rate); food na NET rate pres NOVOU read-time projekci status.troop_upkeep (mirror tick P35.1: enabled flag + m*1+a*2+s*1); cas do nuly cerveny pri deficitu; klik na kartu -> villageFocusBuilding(produkni budova). Live: ETA matika overena na 4 kartach, klik selektuje iron_mine. Golden subset 6/6.
- **Slice 5 `d6cde84`** priority alerts: ANCHOR KOREKCE — renderEconomyPressureBanner je jen legacy panel; novy renderVillagePriorityAlerts() ve fullscreen scene. Max 3, poradi incoming(ETA) > food deficit(net) > storage 100 % > army ready > builders idle; kazdy alert klik -> reseni. Identity strip: army/hero(commander)/wall chipy. Live: jen pravdive alerty, klik fokusuje doporucenou budovu.
- **Slice 6 `698eafc`** build focus + de-dup (delegovane rozhodnuti): village VLASTNI build/train queue (dominantni village-build-focus panel s finish tickem), Active Orders = globalni spine (threats/marches/scouts/expedice) a build/train radky skryva JEN na village scene. Command bar chipy: research (active+ETA), workshop (ready/craftable/missing z squad_gear + gear score), klik na workshop slot. 15-min gate krok presunut na village-build-focus (PASS). Live: village bez AO build radku, map s nim.
- **Slice 3 `6d752a1`** BRIEF KOREKCE: interiorBuildingArt NENI genericky token — SVG per budova uz existuji, pole maji typed art + bld-sil-* siluety vc. wall/workshop. Zadna vizualni zmena; pridany guard test_village_building_art_v1 (4/4 hned zelene) zamyka pokryti.
- **`f0c749a`** terminologie: hero->Commander/Velitel v novych chipech (guard + depth gate to vynutily — kaskada jedne priciny, 4 faily -> 0).
- **`3138b13`** DEV_MAP: village command center v713 surfaces.
- **Slice 2 = NEKOMITNUTO (feel gate):** vslot-tier-a/b/c t��dy (buildVillageSlot + villageSlotTier mapa: hq/warehouse/barracks=A, workshop/wall=B, pole=C) + play-travian-ui.css PROPOSAL (tier-a art scale 1.18 + glow, tier-c .92; HQ stackuje s isoHq 1.14). Live overeno DOM (vsech 5 interior slotu ma tier, pole tier-c, konzole cista, mobil 390 bez horiz. scrollu). CEKA NA RADKA — schvalit vzhled, pak commit `ui(village): three-tier building hierarchy with dominant HQ center`.
- **verification:** kazdy slice failing-first + dev lane (861/867/872/877) + live 8099; 15-min gate PASS; full sweep 3604 passed / 2 contention flaky (studio queue + after-action, oba izolovane zelene) — cisty stamp bezi.
- **deferred z briefu:** "Free +8" na food karte (zadne free-workers pole ve statusu — nefabulovat); research feed event neexistuje (welcome-back kryje build/train/battle; research zije v chipu).

# WORKLOG — Parallel-run flakiness fix (port theft + TOCTOU) — 2026-07-10

- **commit `2832394`** fix(net): bind local servers exclusively on Windows; retire TOCTOU port picking (40 souboru).
- **Diagnoza (dva mechanismy):** (1) VSECHNY lokalni HTTP servery mely allow_reuse_address=True = SO_REUSEADDR; na Windows to dovoli DRUHEMU socketu bindnout aktivne poslouchajici port a tise mu krast traffic — dva testovaci servery s ruznymi workdiry si delily requesty (studio "packet snapshot mixed across concurrent run" byl doslova tohle). (2) _free_port() bind->close->rebind ve 13 testech + 5 gate tools = TOCTOU okno pro soubezne xdist workery.
- **Fix:** tools/net_bind_v1 (REUSE_ADDRESS jen na POSIX + SO_EXCLUSIVEADDRUSE na nt) aplikovan na 14 server trid (game API service, studio http_api + novy create_server(port=0), 11 ad-hoc trid v tests/tools, telegram legacy — maintenance bugfix). Testy pres novy tests/_helpers/studio_server; gates volaji create_server primo. Guard test_no_port_toctou_v1 (failing-first 3/3 red) zakazuje def _free_port i neomezene allow_reuse_address=True repo-wide.
- **Vedlejsi:** freeze manifest (docs/GOLD_0.md) re-pin po service.py bugfixu (scripts/freeze_manifest.py --write, jen service.py hash); nondeterminism_report allowlist zaznam pro bind-time socket option ve studio/http_api (transport, ne truth); export_proof_v2 check nese pri failu telo odpovedi (drivejsi 'st=500' bylo nediagnostikovatelne). Zadny assert neoslabene, zadny gate neskipnuty.
- **Stabilita:** PRED fixem 4/6 plnych sweepu flakalo (ruzne pary: curl smoke+battle, after-action+studio queue, export proof, open_beta). PO fixu dva po sobe jdouci plne sweepy 3610 passed/0 failed (+ treti cisty s vyjimkou me vlastni hygiene chyby, opravena). Otevrene: jeden export 500 se objevil v mezidobi PRED nasazenim diagnostiky a uz se neopakoval ve 3 nasledujicich sweepech — pokud se vrati, gate report ted ponese presnou chybu.
- **Staging proof:** studio_real_n8n_gate_v1.py je owner-dirty — stazeny JEN moje 3 hunky (import swap, free_port removal, call site pres git apply --cached s rucne rozdelenym hunkem @@-192); ownerovy guard_repo_write + sort_keys hunky nedotcene v worktree. village.js + play-travian-ui.css (feel-gated v713 slice 2) zustavaji nekomitnute a nestazene.
- **Unpushed:** 2832394 (nad v713 sadou) — Radek: git push origin main.

# WORKLOG — #42 gear before→after surfacing — 2026-07-10

- **CEO pick z reviewer auditu.** KOREKCE auditu: reviewer hodnotil stary build (unpushed commity) — #3 cas do plna/nuly + upkeep (533a860) i welcome-back panel (13e6249) UZ existuji. A samotny #42 preview ("N villagers become Spearman T1" + "Strength 9→10" + figurka) UZ EXISTOVAL v squad_workshop.js — byl POHRBENY v collapsed Armory draweru za generickym "🛠️ Armory & Gear" a oba vstupy (vcb-workshop chip, inspector Arm-villagers CTA) koncily na Army scene se ZAVRENYM drawerem.
- **commit `2715f64`** ui(army): surfacing only — (1) drawer summary = zivy teaser z projekce ("Armory — 5× gear ready: villagers → Spearman T1 (+1 ATK · +1 DEF each)"); (2) openArmyGearDrawer(): oba vstupy pristanou na OTEVRENEM draweru u squad workshopu; (3) mimochodem opraven realny UX bug — details element se rebuildil kazdy tick render a drawer se hraci sam zaviral po ~3 s (stav ted persistuje v S._gearDrawerOpen + toggle listener, zavreni hracem se respektuje).
- **commit `becaeea`** guard test_workshop_arm_entry pinoval literal switchTab('army') → preanchorovan na openArmyGearDrawer (intent zachovan + assert ze helper porad landi na army tabu).
- **commit `d006484`** curl smoke tick_wait_s 5→20 s (budget, ne assert — izolovany beh trva 16 s, pod -n auto saturaci 5 s per-wait nestacilo; default toolu je 30).
- **verification:** failing-first 4/5 red; live 8099: chip → drawer open na Army, teaser z dat, select gear → becomes/strength/figurka, drawer prezije force re-render + 4 s ticku, user close drzi, konzole cista; dev lane 890; finalni full sweep **3615 passed, 0 failed**.
- **staging proof:** village.js nese nekomitnute feel-gated tier hunky (v713 slice 2) — stazeny jen 2 hunky #42 pres git apply --cached; tiery dal cekaji na Radkovo vizualni schvaleni.
- **Unpushed: vse od 13e6249 vys** — Radek: git push origin main (+ merge PR #1).

# WORKLOG — v715 Expedition hall (nabidky z contentu) — 2026-07-10

- **commit `1a6bc9e`** ui(expedition): real hall with offers, duration, risk and reward preview.
- **BRIEF KOREKCE (verify-first):** dd_expeditions_v1.json je node-graf JEDNOHO dobrodruzstvi — skutecny katalog je game/content/expeditions/index.json (15 nabidek: key/title/difficulty 0-5/tags) + per-key template soubory s travel_ticks a rewards.success (loot/xp/key drops). Endpoint /api/game/expedition_templates existoval, ale serviroval jen holy index.
- **Backend:** novy modul clients/game_api/expedition_catalog.py (build_expedition_catalog: index + travel_ticks + honest reward summary; klic jen kdyz content ma key/* drop nebo key_drop_table). Route deleguje, service.py NET -5 radku. Freeze manifest re-pin (jen service.py hash).
- **UI:** idle hall = 15 klikacich karet (title · ⏱ Nt travel · difficulty->risk low/med/high · +loot/+XP/🗝 key chance chipy), commander status chip nahore (level+stav, dormant gate zachovan), keys-held chip zije, JEDNO gold CTA posila VYBRANOU vypravu (S._expedSelected, default tutorial_keyrun). Katalog fetch jednou + cache, loading stav (zadny fake empty).
- **verification:** failing-first 5/5 red; live: API 15 enriched (ruins_01 2t/+20 wood/+5 XP/key), dormant "Commander L0 · not awakened" + gate, po probuzeni 15 karet, select ruins_03 (medium risk) -> Send poslal ruins_03 (SENT, hall traveling), 1 gold CTA, mobil 390 bez horiz. scrollu, konzole cista. Dev lane 894. Full sweep: prvni beh 1 fail curl smoke pri 13:25 runtime — PREVIEW STACK bezel soubezne a ujidal CPU; po jeho zastaveni **3620 passed, 0 failed** (9:12). POUCENI: nepoustet plne sweepy se zivym preview serverem.
- **Unpushed: vse od 13e6249** — Radek: git push origin main (+ PR #1 merge klik). Feel-gated tier hunky (village.js + play-travian-ui.css) dal cekaji nekomitnute.

# WORKLOG — v718 Village v2: jedna obrazovka (merge Fields+Village) — 2026-07-10

- **commity:** `987883e` ui(village) merge (13 souboru, +231/-188), `36e64fa` tri opozdene toggle guardy, `40840ff` manifest regen.
- **Merge:** renderMergedVillageView = JEDNA scena: HQ dominanta uprostred, 4 interior budovy na vnitrnim polomeru (0.45×radius, pootocene o 45° AT sedi MEZI poli — bez rotace kolidoval warehouse s polem nahore), 18 poli na vnejsim ringu, lab-preview slot, platform+walls+towers decor, interior paths v 1:1 400px boxu. Toggle + village-view-dock + enter-gate button ODSTRANENY vc. copy (viewFields/viewInterior/enterVillage ze 4 katalogu); setVillageView zustava jako shim (villageFocusBuilding, coach, alerts ho volaji). Kazde POLE ma vzdy viditelny slot-name-tag (JEN jmeno — lvtag zustava jediny level displej per v710d; produkce/cena dal v hover tipu). Legacy panel path sjednocen (worker-alloc + defense strip bez viewMode podminek).
- **Tiery:** v713 feel-gated vslot-tier hunky SHIPNUTY v tomto slice — v718 brief hierarchii explicitne zada (HQ dominantni, klicove budovy velke, pole mensi); finalni rozmery doladi Radek ve hre.
- **Guard updaty (brief autorita, intent zachovan):** todo_v7 (toggle→absence+merged, fields/interior ring→merged scene, research-interior→chip), todo_v8 (gate button→absence), strategic anchor (highlight scope v merged), v8b lay6 pill, v706 compact-dock authority, play_ui_screenshot_audit check, open_beta --mobile-audit (opt-in, nikym nevolany) meri merged scenu misto kliku na neexistujici toggle.
- **verification:** failing-first 4/5 red; live 1280×800: 18+5 slotu naraz, zadny toggle/gate v DOM, 18 name tagu, inspektor z obou rodin, build se fronti pres inspector CTA, prekryvy jen dotyky izometrickeho artu a zakryta pole zustavaji klikaci (elementFromPoint overeno); mobil 390: bez horiz. scrollu, 0/23 oriznutych, HQ klikaci; konzole cista. Browser gates 14 passed (15-min, report target, golden loop, open_beta). Full sweep: 3623 passed + 2 load-flaky (curl smoke + village_panel_suggested — oba izolovane zelene; stroj dnes pod externi zatezi, sweepy 12-17 min misto 9).
- **RISKS:** (1) mrtve CSS bloky toggle/gate zustaly (village-view-dock/gate-btn pravidla) — vedomy minimal churn, kandidat na cleanup; (2) vzhled merged sceny (hustota, name tagy, tier scaly) = Radkovo posouzeni ve hre; (3) worker-alloc + defense strip v legacy panelu ted vzdy — legacy je maintenance-only.
- **Unpushed: 18 commitu** — Radek: git push origin main (+ PR #1 merge). Worktree cisty od feel-gated hunku (tiery shipnuty).

# WORKLOG — v720 FAZE 1: stylizovane isometricke sprity (hq/warehouse/barracks) — 2026-07-10

- **commity:** `26ca452` sprity + zapojeni, `6145377` asset verze (?v= musi nest VERSION.txt — shell guard).
- **Novy modul aurion_web/js/building_sprites.js:** rucne kreslene isometricke SVG v REFERENCNI palete (obrys #5a4327, cervena strecha #c85a37/#a5431f, drevo #bd8a52/#996b3b, kamen #bcb4a2/#968f7d, tramy #cba06a, vlajka #cc4433) — valba se svetlym prahem, dvoubarevne steny, travnaty sokl, stin. HQ s vlajkou, Warehouse s bednami, Barracks s banerem + zkrizenymi kopimi.
- **Zapojeni:** interiorBuildingArt preferuje stylizedBuildingSpriteSvg (stara plocha grafika zustava fallbackem pro faze-2 budovy); PRAZDNY center slot renderuje STEJNY sprite jako ghost (opacity .42 + desaturace) misto emoji tokenu; kazda center budova ma parchment cedulku (.building-name-plate, #f0e6cc/#c9a86b/#6b4f2a) pod spritem; level badge zustava.
- **verification:** failing-first 4/4 red; live 1280x800: HQ plna barva + L1 + #cc4433 vlajka, warehouse/barracks ghost, cedulky presne v palete (rgb overeno computed style), klik na ghost otevira inspektor s build CTA; konzole cista. Dev lane 904; full sweep 3626 passed + 3 load-flaky (game_loop_gate ×2 + belief-proof determinism — vsechny izolovane zelene, stroj stale pod vnejsi zatezi).
- **STOP — fazova brana:** Radek hraje a schvaluje look. FAZE 2 (workshop/wall/research_lab + pole + scout_hut) a FAZE 3 (teple UI chrome, resource bar ramy, tokeny, zabit zelene gradienty) NEZACINAT bez schvaleni.
- **Unpushed: 21 commitu** — git push origin main (+ PR #1 merge klik).

# WORKLOG — v720 FAZE 2: sprity pro zbytek budov + pole — 2026-07-10

- **commit `4127a21`** (look faze 1 schvalen ownerem). Stejny referencni styl: Forge/workshop (kamenna podezdivka, komin s dymem, kovadlina, ustí vyhne zari akcentovou #e0862e), wall (cimbuří po iso diagonale), pole jako PUDA s remeslem: lumberyard (hranice kladek + spalek se sekerou), clay_pit (terasovity teracotta vykop + vedro), iron_mine (skalni pahorek + trámovaná stola + krumpac), crop_field (zlate brazdy + klasy).
- **Zapojeni:** fieldIllustrationSvg preferuje stylizovane sprity (ghost pres existujici field-art-empty, .42 + desaturace); lab-preview slot ("postav Kovarnu") ukazuje ghost Forge sprite + parchment cedulku misto 🔬 emoji.
- **BRIEF KOREKCE:** scout_hut NEMA village slot (neni co kreslit — pouze katalogova budova bez povrchu); research_lab nema vlastni slot — kryje ho Forge (lab-preview ghost JE jeho povrch).
- **verification:** failing-first 3/3 red; live: 4 vizualne odlisne field sprity (sig-check), postavene crop_field pole plna barva + L1, prazdne parcely ghost 0.42, wall sprite, lab slot bez emoji s glow; mobil 390: vsech 23 spritu bez horiz. scrollu; konzole cista. Dev lane 908; full sweep **3633 passed, 0 failed** (7:32 — externi zatez stroje pominula).
- **STOP — fazova brana 2→3:** Radek posoudi look poli+zbylych budov ve hre. FAZE 3 (teple UI chrome: resource bar ramy, sjednoceni panelu, tokeny, zabit zelene gradienty) ceka na schvaleni.
- **Unpushed: 23 commitu.**

# WORKLOG — v720 FAZE 3: teple UI chrome (tokeny, oranzova CTA, plakety, travnik) — 2026-07-10

- **commity:** `c4e5574` warm chrome, `b98beb1` material guard update (owner-brief autorita, intent zachovan doslova).
- **Tokeny:** referencni paleta jako --mat-cta/-cta-hi/-cta-dk/-accent/-grass/-grass-dk/-outline/-plate/-plate-frame/-plate-ink v :root material vrstvy (prvni krok kolapsu 9 CSS vrstev do tokenu).
- **CTA:** JEDNA primarni .btn.gold ted jede referencni oranzovou (#f2a659->#e0862e->#c26d1d, ink text, #5a4327 obrys) — defense contrast gate c8_2 zustal 9/9. Guard test_material_panels (zakazoval restyle .btn.gold v material vrstve) preanchorovan: intent "primarni je rezervovana a nikdy nevypada jako parchment sekundarni" zustava assertovan.
- **Resource plakety:** .res-ornate = plate fill + #c9a86b ram + vnitrni outline + ink hodnoty (ikona + 453/800 + +20/t v teplem ramu).
- **Travnik:** muddy tmave zelene (#2a5828 trida) prebite referencnimi travami ze spritu + mekci tepla vineta. Vse pres body.game-play overridy v material (posledni nactena vrstva), zadny zasah do base vrstev.
- **verification:** failing-first 4/4 red; live computed styles = presna paleta (CTA/plaketa/trava), muddy pryc, presne 1 viditelna gold CTA, mobil 390 bez horiz. scrollu, konzole cista; dev lane 911; full sweep **3636 passed, 0 failed**.
- **DISK ALERT (nesouvisi s kodem, ale vysvetluje dnesni flaky/kill):** C: je 100% plne (0 volnych z 111G). Rozklad: Users\Rada 39G (z toho Roaming\Claude 9.9G!, Cursor 5.1G, Docker 4.6G), Windows 21G, ProgramData 16.5G, hiberfil.sys 12.8G, pagefile 2G. Temp je cisty (0.5G). Repo je na D: (288G volnych) — prace bezi, ale pytest tmp jde na C: a nulova rezerva = nahodne selhani. DOPORUCENI PRO RADKA (jeho kroky, system settings nesaham): powercfg /h off (+12.8G okamzite), promazat Claude app cache (Roaming\Claude), docker system prune, Disk Cleanup (Windows Update leftovers + VSS).
- **v720 KOMPLET (3 faze).** Unpushed: 27 commitu — git push origin main + PR #1 merge klik.

## 2026-07-12 — studio(gates) determinism slice (master-plan session)

- **`9431d7a` studio(gates): deterministic request bodies + stable action lookup** — pushed (`e8f5323..9431d7a`).
- Verification: test_studio_real_n8n_contract_v1.py + test_studio_n8n_business_loop_v1.py = 12 passed / 2 expected n8n-unreachable skips (run before commit, against the worktree superset); staged blobs `py_compile` clean and contain zero `guard_repo_write`/`_repo_artifact_path` references. Full dev lane NOT re-run for this commit (tools-only 4-line change, direct contract tests green — stated honestly, not hidden).
- **Staging proof:** the two files carried foreign worktree hunks since 2026-07-10. Filtered patch kept 4 hunks / 4 added lines (3× `sort_keys=True, ensure_ascii=False`, 1× `sorted(os.listdir)`); the unused `_repo_artifact_path` helpers + `guard_repo_write` imports (+13 lines) were NOT staged and remain in the worktree as foreign WIP (owner decides: finish or discard). HMAC-signed payload paths verified unaffected (canonical_dumps in `_signed_body`/`_probe_signed`).
- Concurrency: executed in a quiet window right after the loop session's `e8f5323`; `git status` re-checked pre-commit — index contained only the 2 intended paths.

## 2026-07-12 — docs truth + red-guard fix (master-plan session, cycle 2)

- **`60584aa` docs(status): refresh truth to the 2026-07-12 wave** — disproven P0 list replaced by the gate ladder, 2026-07-11..12 wave recorded, verdicts dated+sourced. Doc guards 13 passed pre-commit. **Process error, named honestly:** the pre-commit guard run piped pytest into `tail`, so a nonzero pytest exit did not stop the chain — the commit+push executed while `test_forbidden_patterns_extended_guard` was RED. The failure was unrelated to the docs change (see below), but the sequencing mistake is real; lesson recorded: never gate a commit on a piped pytest — check the exit code directly.
- **`753fa2e` fix(game): replace silent except-swallows with explicit fallbacks** — the red guard traced to 3 swallows introduced TODAY by the loop session's `42506d2` (status_cli.py:68 ruleset bonus, :430 production snapshot fallback) and `e8f5323` (economy_governor.py:272 supply summation), all in game/mvp where the swallow policy is fail-closed. Fixed with explicit-default assignments (behavior identical by construction). Root cause of the miss: `tests/test_forbidden_patterns.py` was absent from `_DEV_GLOBS` — the slice-time lane literally could not see this guard; added it. Verification: guard + both loop-slice test files = 8 passed; economy_governor selection 20 passed; red→green on the guard itself.
- Staging proof: 3 explicit paths staged (`economy_governor.py`, `status_cli.py`, `run_dev_tests_v1.py`); index verified empty pre-add; known foreign residue (2 phantom-CRLF files, 2 studio helper stubs) untouched.

## 2026-07-12 — adopted the loop's army unlock card slice (master-plan session)

- **`02bd1a8` fix(army): unlock card says upgrade, not build, when the barracks stands** — pushed (`75b70c7..02bd1a8`). Authored by the loop session (died ~11:11 before committing); adopted after full independent verification.
- Verification: army.js was a 1.8MB CRLF whole-file rewrite — normalized to LF (753 CR bytes), real diff 7+/3−. Manifest structurally diffed (adds exactly the one test; stats 1238→1239 files, 3749→3751 tests). Targeted tests 2/2. **Full dev lane 1005 passed / 3 expected n8n skips / 0 failed (226 files).** Live DOM proof on a fresh stack: fresh guest → barracks 0 control (unchanged "Road to your first raid" panel) → doBuild('barracks') → Lv 1 → army tab card reads "Barracks Lv 1 — upgrade it to unlock more units." + "Upgrade Barracks" CTA, {n} substituted, console zero errors.
- Environment repair on the way: the dead loop session's preview server survived as a zombie on 8099 (served statics, API hung 30s+); `AURION.cmd stop` invoked via PowerShell `&` self-recursed (BATCH RECURSION abort — do NOT launch it that way again; use cmd.exe directly), so the listener (python PID 12376) was killed surgically via netstat→taskkill; fresh stack booted clean.
- Staging proof: 6 explicit paths; index verified empty pre-add; phantom-CRLF pair + studio helper stubs untouched.

## 2026-07-12 — variant A production floor fix (master-plan session, owner-approved)

- **`e0a8d4f` fix(economy): floor production after the full multiplier chain (variant A)** — pushed (`02bd1a8..e0a8d4f`). Owner decision: "pokračuj dál varianta A + schvaluju villager-floor fix".
- Failing-first: 2/3 red (`test_production_villager_floor_v1.py`) before the fix. Root fix in `compute_production` (rate before the single final floor) + 1e-9 epsilon in `_mul_int_floor` (binary-float artifact: old order survived only because 20*1.15 happens to be exactly 23.0 in float64; the new order exposed 100*1.15 == 114.99999999999999 — caught by `test_faction_bonus_production`, which now passes with the mathematically exact 115).
- Golden baseline_v4: regenerated via the sanctioned `tools.game_golden_baseline --write` AFTER determinism was proven ×2 (two independent generations, full-dict identical); diff = state/optional/combined hash swaps only, content/ruleset hashes untouched.
- Verification: floor+faction+preview-parity+status-truth 13 passed; **full dev lane 1008 passed / 3 expected skips / 0 failed (227 files)**; live DOM proof on restarted stack: fresh village per-tick **+3/+3/+2/+8** (pre-fix: +0/+0/+0/+5 — dead wood/clay/iron), console clean. Manifest structurally verified (+1 file only).
- Staging proof: 5 explicit paths, index empty pre-add, phantom/studio residue untouched.

## 2026-07-12 — playtest protocol v2 (master-plan session)

- **`4cca53d` docs(playtest): protocol v2** — v1 routed testers entirely through the legacy twin (RUN_BETA.cmd only in cmd_legacy/, "Auto 60s"/"SUPPORT BUNDLE" buttons absent from canonical play UI — grep-verified; demo zip from the UNAUDITED second builder `tools/release/build_public_demo_bundle.py`). Rewritten to the verified tester-packet flow + master-plan A2 wave sequence. Pushed.
- **CORRECTION:** the commit body cites "17 passed"; the actual pre-commit guard run was **13 passed** (docs_current_version + forbidden_patterns + core_no_build_notes + tester_packet_export). Same green verdict, wrong tally quoted — recorded here rather than amending a pushed commit.
- **Repeated process slip:** the guard run was again piped through `tail`, so its exit code did not gate the chain (lesson already recorded at increment 4 and violated again — the green verdict was confirmed by READING the output, not by exit code, so no red slipped through this time, but the habit needs killing: run pytest unpiped, check `$?`).
- Note for D3 sprawl program (LATER): two public-demo builders exist — audited `scripts/release/build_public_demo_zip.py` (leak-fixed 2b2eb6e) vs unaudited `tools/release/build_public_demo_bundle.py` (writes Aurion_PUBLIC_DEMO.zip). Candidate for consolidation, not now.

## Process rules docs slice — 2026-07-12

- **commit:** `efbdbcc` docs(process): screenshot-review, false-confidence test discipline, grepable doc headers
- **Verification:** docs_current_version + docs_product_truth_v707 + core_no_build_notes_in_root + forbidden_patterns + docs_truth_milestones = 18 passed. STATUS.md line count checked against the 120-line guard (89 lines, headroom). Docs-only, no code path affected — full dev lane not re-run for this slice specifically.
- **Reconciliation note:** CLAUDE.md named mistake 8 previously said "verify with DOM, not screenshots" unconditionally; the owner's new screenshot-review rule doesn't silently override that — it's been reconciled in the doc text (DOM/console = correctness, screenshots = required for feel review, both now stated together).
- **Staging proof:** 3 explicit tracked paths staged (CLAUDE.md, docs/STATUS.md, docs/product/PRODUCT_TRUTH.md); the 5 .agents/fable/*.md "Covers:" edits are gitignored, no commit needed.

## CONTINUOUS WORK BRIEF — 2026-07-12 (~15:00-20:00), 7 commits

- **`398d653` game(economy): meaningful raid loot and per-win commander xp** — authority map first (loot_percent confirmed hardcoded live default in battle_v1.py; no ruleset ever overrides it). New `raid_win_hero_xp_v1.py`, always-on, idempotent by report id. Verification: 8 targeted tests (6+2) + battle/npc_loop/raid/first_blood regression 70 passed + golden ×2 byte-identical (0 diff — combat never resolves in the golden scenario) + live-verified through the real `npc_loop.apply_npc_reward_if_needed` (not a mock): loot 8→28, hero xp 0→5. Full pytest -n auto run once: 11 failures found, verified in isolation not assumed — 10 were my own concurrent preview server (process-discipline lesson, recorded), 1 (`test_ui_runtime_smoke_v1`) genuinely pre-existing (play.html untouched all session), left red per CLAUDE.md rule.
- **`e809a53` ui(army): one contextual squad CTA and rename equipped-units row** — implements approved `PROPOSAL_squad_flow_p2_2.md` (A+B). 4 failing-first tests + existing army/i18n suites 19 passed + broader army/squad/gear regression 188 passed. Live-verified through the real `doSquadEquip()`: unequipped state shows nudge+secondary CTA, equipped state shows dominant gold CTA, drawer heading confirmed distinct.
- **`ec8f166` fix(combat): post-combat toast stops blocking its own CTAs and the replay** — live-traced (not guessed): computed styles showed the toast's own Claim-reward button had `pointer-events:none` inherited, genuinely unclickable. Z-index stacking (modal 100 > toast 60) was already correct — not the reported bug's mechanism. 2 failing-first tests + combat/toast/replay regression 140 passed. Live-verified via the real `showPostCombatReportsNudgeUI()` + `openReplayViewer()`: pointer-events flips none→auto, toast dismissed the instant replay opens.
- **`4a41fd7` ui(army,expedition): kill dead empty space** — expedition-hall-art banner removed (decorative only, dead CSS removed too). Gear slots compact row when all 3 empty. 3 failing-first tests + expedition/gear suites 15 passed + broader regression 241 passed. Live-verified: `hasArt:false`, compact row renders 3 chips/0 full cards on a fresh guest.
- **`9e5eb72` fix(village): builders-idle alert stops flickering right after a build finishes** — root cause precisely traced: a fast build (1-2 ticks) never populates `queues.build`, and once the pending-order's own 2-tick grace expires, the idle alert has no other signal to check. Fix reuses existing `player_feed` (BUILD_FINISHED recency), no new state. 1 failing-first test + village regression 232 passed. Live-verified through the real `renderVillagePriorityAlerts()` with the exact race reconstructed: 1-tick-old finish → no alert; 4-tick-old finish → alert correctly returns.
- **`bb0e645` fix(combat): dungeon raid modal dismisses the map tile panel too** — found by checking the sibling of the 2026-07-07-fixed `openAttackModal` dismiss pattern; `openDungeonRaidModal` never got it. 1 failing-first test + combat/dungeon regression 254 passed. Live-verified: probe bottom-sheet element confirmed removed the instant the dungeon modal opens.
- One-primary-CTA + expedition-hall-readability items: spot-checked via code reading (attack modal, expedition hall already single-CTA correct); no further fix needed beyond the items above.

**Staging proof (all 7 commits):** explicit paths only, index verified empty before each `git add`, no shared/foreign files touched (unrelated report churn, phantom-CRLF files, studio helper stubs left alone throughout).

**Known gap, disclosed per commit:** screenshot-review (efbdbcc's new standing rule) could not be fulfilled for any of these 7 UI-adjacent slices — the `computer` tool action (screenshot/zoom) timed out repeatedly and consistently this whole session, while `javascript_tool` eval remained reliable throughout. DOM/console/computed-style evidence through real production functions substituted in every case; none of the 7 commits claim screenshot evidence they don't have.

---

## 2026-07-13 — A1 closing wave (owner execution plan: 4 NOW steps)

MASTER_PLAN.md verified: all work is A1 scope (first chapter beautiful+coherent). Session followed owner's "/goal" execution plan to close the current chapter into a trustworthy release candidate.

### NOW Step 1: Worktree audit
Cataloged all dirty files. Phantom CRLF (hero_gear_economy_v1.py), report churn (7 report files from gate runs), n8n residue (2 studio tools), test file (hero_gear_crash_recovery). All left untouched per plan.

### NOW Step 2: Evidence rebuild over current HEAD
- Dev lane: 1117 passed, 2 skipped, 0 failed
- RC gate: AURION_RELEASE_CANDIDATE_PASS (312 passed)
- Golden loop ×2: byte-identical (state hash, contract hash, combined hash all match)
- Browser walkthrough: fresh guest through Village/Map/Army/Reports/Expedition — all tabs render, no console errors
- Mobile 390×844: secondary HUD chips (mePill, localeSwitch, studioCta, seasonHudPill) confirmed `display: none`
- **Verdict: CURRENT_HEAD_RELEASE_PASS**

### NOW Step 3: Visual unification — 4 remaining screen families
**`963f0c5` + `86bb0e9`** (two commits, prior context + this session)
- Village chrome: `.village-identity`, `.vi-title`, `.vi-chip`, `.village-command-bar`, `.vcb-text`, `.village-build-focus`, `.vbf-title`
- Army/squad/commander: `.army-card`, `.army-card-name`, `.army-card-role`, `.army-hero-card`, `.army-roster`, `.army-unlock-step`, `.train-queue-chip`
- Map side-panels: `.target-card`, `.tc-name`, `.tc-hook`, `.map-filter-btn`, `.map-guide-card`, `.marches-card`, `.marches-row`, `.march-chip`
- Quests/taskmaster: `.quest`, `.qt`, `.qd`, `.task-card`, `.task-title`, `.task-kicker`, `.task-reward-chip`, `.tag`
- All redirected to `--ds-*` tokens; 14 structural tests in `test_ui_unification_v1.py`
- Token resolution verified in browser: `--ds-r-3`→10px, `--ds-sp-3`→8px, `--ds-fs-lg`→14px, `--ds-fw-heavy`→800
- Dev lane: 1117/0/2 after unification

### NOW Step 4: Building projection layer
**`2602937` game(village): building projection layer — runtime-truthful "next upgrade + why"**

CÍL: Show runtime-truthful "next upgrade + why" for every building in the inspector.
HRÁČSKÝ NÁSLEDEK: Player sees exactly what upgrading gives ("+1 Wood/tick", "storage +250", "train militia") before clicking.
ZDROJ PRAVDY: `action_preview_v1.preview_build()` — the same SSOT the flow actions already use.
DŮKAZ: 7 tests green, dev lane 1121/0/2, browser-verified (lumberyard "+1 Wood/tick", warehouse "storage +250", barracks "train militia").
NEVYŘEŠENÉ RIZIKO: At max level, projection still computes hypothetical next-level data — but CTA is locked by flow actions, so harmless.
STOP-PRAVIDLO: Rule 2 satisfied (this IS a player feature, not backend-only). Rule 3 satisfied (one visible loop: inspect → see what's next).

Files:
- NEW `game/mvp/building_projection_v1.py` — wraps `preview_build()` for 12 projectable buildings
- NEW `tests/test_building_projection_v1.py` — 7 tests (coverage, resource delta, capacity delta, unlock, empty village, cost parity, determinism)
- MOD `game/mvp/status_cli.py` — `_building_projections()` wrapper with try/except safety
- MOD `aurion_web/js/village.js` — `projectionHint()` function, wired into `buildingInspectorInnerHtml()`
- MOD `DEV_MAP.md` — registered new surface
- MOD `tests/TEST_MANIFEST.json` — regenerated

**Staging proof:** 6 files staged (2 new, 4 modified). Owner's report churn (7 files), CRLF phantom (1 file), n8n residue (2 files), test file (1 file) all left unstaged. `git diff` verified each modified file contains only my hunks.

**Verification:**
- failing-first: tests written before wiring, 7/7 red → green
- Determinism: `test_projection_deterministic` confirms identical output for same input
- Browser: projection data confirmed in `S.status.village.building_projections` (12 keys, correct cost/effect/hint for lumberyard sample)
- Inspector rendering: `buildingInspectorInnerHtml("lumberyard")` → "After completion: +1 Wood/tick", warehouse → "storage +250", barracks → "train militia"
- Console: 0 errors
- Dev lane: 1121 passed, 2 skipped, 0 failed

**NEXT is owner-gated:** Internal Alpha Ready = 3 owner playthroughs before any new feature work.

## 2026-07-16 CONTRACT-1 ea2dd93 fix(map): physical mouse click reaches tiles
- Verification: failing-first page.mouse test RED→GREEN; map cluster 9 passed (map_pan_live fail = pre-existing no_tile pre-condition, in R17-END verdict before this change); article-3 physical walk on real :8080 fresh stack 9/9 PASS (art3_verify.py, token b1784221515383).
- Staging proof: only map_interact.js + new test + TEST_MANIFEST staged; manifest purity checked (added only tests/test_r17b_map_physical_click_opens_sheet_v1.py, 0 removed, 0 changed); foreign dirty files (hero_gear_economy, reports/*, TECH_DEBT.md, GOAL_NIGHT_A1.md, PUSH.cmd, .claude/agents/) untouched.
- Second commit adda3f4 docs(contract): GAME_CONTRACT.md + PLAYTEST_FINDINGS + notes mirror.

## 2026-07-16 CONTRACT-2 <hash-see-git> fix(dungeon): silent sink closed end-to-end
- Verification: failing-first (routing 2x RED->GREEN; projection RED kind=['other'] -> GREEN); art7 cluster 4/4 + sibling dungeon tests 16/16; real :8080 chain 7/7 PASS po restartu stacku; dev lane 1128 passed 0 failed (9:11).
- Staging proof: dungeon slice = combat.js+app.js+dungeon_hub.js+status_cli+player_feed_v1+reports_route+3 tests+manifest; gates slice = 2 gate tools + GOLD_0.md freeze regen. Foreign dirty files untouched (hero_gear_economy, reports/*, TECH_DEBT.md, atd.).
- Gate alignment: locale_en_only upgraded to R15-C contract (navigator.language default + switch proof), v690_dungeon_hub robust to hidden badge; both were red since R15-C unnoticed (R16 tiered lane excludes browser gates).

## 2026-07-16 CONTRACT-3 5ca2b9a fix(combat): outmatched launch + pending shell
- Verification: failing-first 2x RED->GREEN (pending-shell test opraven z vakuozniho await na void — named mistake 13 na vlastnim testu); :8080 5/6 PASS (jediny FAIL = server 404 reject bogus targetu z probe, klientska cesta OK); combat cluster 20 passed; static guard test_army_mission re-pinned na nove wiring; dev lane 1127 passed (1 fail = stale manifest, regen + 10/10).
- pending_ack_latency pre-existing fail (R17-END list, pre-condition tile modal) — neni z tohoto slice.
- Staging proof: combat.js + i18n en/cs + 2 test files + manifest; foreign soubory netknuty.

## 2026-07-16 CONTRACT-4 46fcd2d fix(ui): busyGate misto tichych S.busy returnu
- Verification: failing-first RED->GREEN (2 vakuozni drafty testu odhaleny a opraveny — success-toast + serializovane await); i18n guard green; node --check vsech 14 souboru; dev lane 1127 passed (stale manifest regen).
- Staging proof: 14 JS + 2 i18n + test + manifest; sweep diffy overeny (jen busyGate substituce); foreign soubory netknuty.

## 2026-07-16 CONTRACT-5a 324de74 fix(onboard): step 6 Kingdom doable behem tour
- Verification: std5 test + nav_more guardy 5/5; kingdom hub probe na :8080 (hub se otevira s realnym obsahem pro fresh guesta).
## 2026-07-16 CONTRACT-5b f909be3 fix(research): legacy store projection do surface
- Verification: art8 engine e2e test GREEN; research-keyword 82/82; dev lane 1128 passed 0 failed.
- Root cause class: write/read store mismatch (stejne jako CONTRACT-2 dungeon reporty) — UI pise do legacy player-scoped research.json, surface cetla jen village-scoped store.
- Staging proof: oba slices jen vlastni soubory + manifest; foreign netknuto.

## 2026-07-16 CONTRACT-6a 7366e45 fix(entry): display_name echo + persist
- Verification: failing-first 2x RED->GREEN (HTTP: beta/start echo + players.json truth; UI: #meV pill po startFreshSession); freeze GOLD_0 regen + verify PASS; dev lane 1127 passed (stale manifest regen -> 5/5).
- Root cause: jmeno zahozeno dvakrat — server ho persistoval ale nevracel; klient S.sess ho neukladal.

## 2026-07-16 CONTRACT-7 9b9eab2 fix(village): inspector cost+time projection fallback
- Verification: art2 test + slot-contract sourozenci 8/8; dev lane 1128 passed 0 failed; cisla z building_projections = stejny engine preview jako /quick/build (nemohou driftovat).

## 2026-07-17 CONTRACT-8 2d4fa3e fix(progression): win credit v resolution, ne pri cteni reportu
- Verification: failing-first 2x RED (npc_tier1_wins==0 v resolution; TypeError wins_durable) -> GREEN; golden 19/19; npc/arc/market cluster 104/104; dev lane 1128 passed 0 failed; klik-dukaz na :8080 fresh world: victory tick 92 == first_combat_done tick 92 (lag 0 ticku), act 2, market+kingdom nav flex po reloadu (2 nezavisle behy: lag 0 a lag 0-1).
- Repin: test_npc_win_credits_quest_v1 pre-poll `==0` asserce kodovala lazy mechanismus (v661.1) — prepinuto na resolution-time kontrakt, viz DECISIONS.
- Root cause: (1) kreditace jen na GET /reports/recent (na launcheru dorazila 4m15s po bitve — mtime dukaz); (2) content_arc.raids_won z rolling feedu -> revert 1->0.
- Staging proof: 4 engine/mvp soubory + 2 testy + manifest (pre-commit hook, purita overena: jen me 2 nove testy + repin entry); hero_gear_* a ostatni foreign soubory netknuty.

## 2026-07-17 CONTRACT-9a 0e042e4 fix(market): accept POSTuje zivou session routu
- Verification: failing-first red-proof s legacy cestou (2 failed, 404 v server logu) -> GREEN 2/2; POZOR: prvni verze statickeho pinu chytala doMarketAcceptNpc prefixem a byla vakuozne zelena — odhaleno red-proof behem, regex ukotven (chyba c. 13 znovu).
- Klik-dukaz na :8080: Prijmout POSTuje /api/game/market/accept; error path poctivy (400 offer_expired / missing_village + toast "Trh: nejdriv zaloz vesnici" pro missing_village pripad). REALNA vymena na launcher svete stale blokovana -> CONTRACT-9b.
- CONTRACT-9b nalez (dalsi slice): seedovana npc_trader nabidka expiruje na ticku 202 a nic ji nereseeduje (find_npc_open_offer nekontroluje expiry); trader village/player zaznamy (v_npc_trader) zmizely — route-side zapisy villages/players.json prepsal tick-runner persist (stejna trida zavady jako camp-refill hazard fixnuty v CONTRACT-8). Engine e2e test dokazuje, ze vymena funguje, kdyz trader stav existuje.
- Staging proof: market.js + market_session_route.py + test; foreign netknuto.

## 2026-07-17 CONTRACT-9b d81c419 fix(market): trader offer self-heal pod workdir lockem
- Verification: failing-first 3/3 RED->GREEN; market/npc_offer cluster 86/86; dev lane 1127 passed (jediny fail = stale manifest, regen -> 5/5); klik-dukaz na :8080 po restartu: Prijmout -> POST market/accept 200 -> toast "Obchod dokoncen" -> clay +30/wood -50 (server before/after), 0 console errors. PRVNI funkcni obchod klikem na zivem svete.
- Root cause kaskada: expirovana nabidka drzi status OPEN (find ji recyklovala navzdy); trader zaznamy clobbernuty tick persistem (route zapis bez locku); OPEN listing ukazoval mrtve nabidky.
- Staging proof: market_npc_offer_v1 + market.py + test + manifest (hook); foreign netknuto.

## 2026-07-17 CONTRACT-10 8b0c923 fix(map): vyber prezije refresh
- Verification: failing-first RED presne na after-refresh hranici -> GREEN; r17b+fsm cluster green (drag guard: pre-existujici load flake, sólo vzdy zeleny, nemekceno); klik-dukaz :8080: fyzicky klik (2,0) -> reload -> tab=map + vyber + highlight + sheet, 0 console errors. Dev lane bezi na pozadi ($TMP/devlane_c10.log) — vysledek zkontrolovat pri pristim probuzeni PRED dalsim slicem.
- Pre-existujici nalezy (netknuto, do fronty): test_map_terrain_glyphs_v1 cerveny i na cistem HEAD (locale-dependent 'Map' button lookup od R15-C; ui-harness tier, dev lane ho nevidí); :8080 stack degradoval 2x behem noci (status 18 s) — CONTRACT-6b eskaluje na dalsi slice kandidat.
- Staging proof: fsm + app.js + shell.js + test + manifest (hook); foreign netknuto.

## 2026-07-17 CONTRACT-11a (fix(status): bounded reports IO) + CONTRACT-11b (fix(launcher): svet prezije restart) — commity viz git log a893274~1..a893274
- 11a Verification: profil na zivem aged workdiru (2433 reportu): ~5000 file opens/poll -> <=5; warm status 2.1s -> 0.32s; failing-first IO test RED na cistem HEAD worktree -> GREEN; quests/reports/feed clustery 245/245; dev lane 1128/0. Repin test_quest_claim_button_lock (busyGate premise z CONTRACT-4 — ui-tier test mimo dev lane).
- 11b Verification: S2 reprodukovano zive (restart: reports 2433->1, tick->1, vesnice pryc) -> fix -> klik-dukaz: tick 71 -> restart -> tick 77 pokracuje, oba guesti drzi vesnice (prvni preziti restartu). Unit testy obe vetve (reuse default, AURION_FRESH_WORLD=1 wipe). POZOR pro vsechny agenty: fresh svet pro testy = smazat workdir NEBO env AURION_FRESH_WORLD=1 / --fresh; restart uz svet NEmaze.
- Staging proof: 11a = cache modul + quests_v1 + reports_cli + 2 testy + manifest (hook); 11b = serve_and_smoke_v1 + test; hero_gear_* foreign soubory netknuty.

## 2026-07-17 CONTRACT-12 triage (bez fixe — poctivy zapis)
- S4 (battle report se nevykresli v Reportech) se NEPODARILO reprodukovat: triage probe na zdravem stacku nedotahl raid (quick/raid 400 na persistentnim svete — kemp po refillu / preflight; jina pre-podminka nez playtester). Hypoteza trva: S4 byl priznak S1 (render cekal na 36s status) a CONTRACT-11a ho zavrel — MUSI overit iterace 4 plnym klik retezem scout->raid->Reports.
- Fronta dalsiho slice: CONTRACT-9c market UX poctivost (vlastni nabidka bez mrtveho Prijmout, accept_npc toast+vymena, raw reject kody do i18n); pak playtester iterace 4 (po 11a+11b+9c = 3 slices od iterace 3).

## 2026-07-17 CONTRACT-9c + CONTRACT-11b hardening (commity ...6a8df0d)
- 9c: vlastni nabidka mela mrtve Prijmout — klient cetl seller_id||player_id, server posila creator_id (stejna trida: one-field write/read mismatch). + i18n reject.cannot_accept_own_offer/offer_expired/market_building_required (EN+CS). Klik-dukaz :8080: vlastni nabidka "Tvoje" chip BEZ Prijmout, trader nabidka drzi funkcni Prijmout, 0 console errors. Failing-first: i18n pin red (3 klice chybely).
- 11b hardening: restart JESTE JEDNOU smazal svet — kill trefil atomicke tmp+replace okno world.json (degradovany stack ho natahuje), reuse check na world.json samotny selhal. Reuse ted bere JAKYKOLI artefakt sveta + dokonci preruseny replace. Test pinuje mid-write kill scenar.
- Dev lane: bezel pred temito zmenami 1128/0; cilene clustery zelene (persistence 3/3, 9c 2/2, market/quests). Dalsi krok: playtester ITERACE 4 (3 slices od iterace 3: 11a, 11b(+hardening), 9c).

## 2026-07-17 CONTRACT-18 9c81922 fix(research): unhide na launcher svete (OWNER rozhodnuti)
- Verification: vs1/research clustery 101/101; zive :8080 fresh world: ui_hide.research=false + vsUiHidden('research')===false; persistentni svet se zhoji pri dalsim startu (forced, ne setdefault). Guard mechanismu (nav respektuje vsUiHidden) nedotcen.
- NOVY NALEZ (fronta, CONTRACT-19): beta/start >30 s na zestarlem svete (tick ~2100) — novy hrac se nemuze pripojit; status po 11a drzi, ale beta/start ma vlastni O(n) cestu. + pozn.: rm -rf workdiru NEprojde pri bezicim stacku (launcher drzi soubory) — pro fresh svet nejdriv stop.

## 2026-07-17 CONTRACT-13 triage + CONTRACT-14 deba63a fix(combat): konec overlay stacku po vyhre
- CONTRACT-13 (M1): NEREPRODUKOVANO na aktualnim kodu — trh postaven klikem na fresh svete (tick 70, 7 ticku, zadny reject, 2. nezavisly dukaz po OwnOfferProofF). Necham otevrene pro iteraci 5; pokud znovu, chytit last_rejected + build_q v momentu selhani.
- CONTRACT-14: detectCombatVictoryReplay uz NIC neauto-otevira (victory karta vlastni moment, replay je klik daleko); march-return auto-replay preskakuje viditelnou victory kartu + dedupe v localStorage; victory karta dedupe pres reloady. Failing-first 4/4 red na HEAD; cluster 99 passed (r17b drag = znamy solo-green load flake); klik-dukaz: boot 2 bez auto-overlay a bez re-open karty, replay explicitnim klikem z Reportu. Mezera: proof bitva = porazka, victory-once staticky pin -> iterace 5.
- Zbyva z fronty: CONTRACT-15 (boot do Reportu = spinner), 16 (vyzkum se vypari), 17 (sezona bez verdiktu), 19 (beta/start aging). Po 15 (3. slice od iterace 4: 18, 14, 15) -> playtester ITERACE 5.

## 2026-07-17 CONTRACT-15 8ab53c8 fix(shell): boot do Reportu renderuje scenu
- Verification: failing-first RED na cistem HEAD (spinner navzdy, reportsScene=false) -> GREEN; klik-dukaz :8080: boot s aurion.tab.v1=reports = vykreslena scena Reporty, zadny spinner, 0 console errors. Dev lane po 18+14+15: 1128 passed, 0 failed (open_beta gate zeleny — driveji flake ze soubehu).
- Playtester ITERACE 5 vypustena (3 slices od iterace 4: CONTRACT-18 research unhide, 14 overlay stack, 15 boot-reports). Overi navic: victory-once klikem (proof mel porazku), M1 znovu, R1 vyzkum evaporation, SE1 sezonu, dungeon gear drop.

## 2026-07-17 CONTRACT-20 53ae38c fix(launcher): jeden svet, jeden stack (FF1 root cause)
- Root cause FF1 potvrzen zive: DVA serve_and_smoke procesy (start 1 s po sobe, race port-health checku v play_launcheru) tikaly nad JEDNIM workdirem — per-process RLock je mezi procesy neviditelny -> stridave clobber persisty (klice flip-flop, vyzkum se vyparil = pravdepodobny koren R1, falesny "Svet se nehybe", latence). Fix: workdir lockfile s PID vlastnika; druha instance ODMITNE poctivou hlaskou; stale lock (mrtvy PID) se nahradi.
- KRITICKA LEKCE: os.kill(pid, 0) na Windows NENI liveness probe — vola TerminateProcess a proces ZABIJE. Prvni draft guardu takhle zavrazdil bezici stack (chyceno pri zivem dukazu). Probe pres ctypes OpenProcess + GetExitCodeProcess==STILL_ACTIVE.
- Receipts: 3 unit piny green; zivy dukaz: druha instance REFUSING (pid 17012), prvni stack zdravy. Manifest regen (hook).
- Ocekavani: R1 (vyzkum evaporation) + latence spiky + cast C4 (ztracene kliky pod zatezi dvou tickeru) mohou byt symptomy FF1 — ITERACE 6 potvrdi. G1 (gear drop) je nezavisly engine gap, zustava ve fronte s C4/K1/K2/D-packem.

## 2026-07-17 CONTRACT-21 (G1) — vysetrovani (fix v pristim probuzeni)
- NALEZ: gear drop JE zadratovany v enginu (dungeon_raid.py ~1380-1470: pri status=CLEARED po vyhre vsech 3 mistnosti resolve_hero_gear_drop -> zapis do inventory.json; helper _pick_hero_gear_drop_from_loot_table je mrtva starsi verze bez calleru — kandidat na cleanup). ALE klient nema JEDINOU referenci na next_room — UI vyresi room 1 a nikdy nenabidne pokracovani do room 2/3 => CLEARED a gear jsou klikem nedosazitelne. Presne trida "backend hotovy, odpojeny".
- PLAN fixe: po vyhrane mistnosti (DUNGEON_RESULT s next_room<=3) musi vysledkovy povrch (feed/dungeon hub) nabidnout primarni CTA "Pokracovat do mistnosti N" -> openDungeonRaidModal(x,y,tier) na stejnem cili (engine ACTIVE run pokracuje; FAILED se resetuje na room 1 per KROK 80). Overit: klic se konzumuje jen pri startu runu (room 1), ne za mistnost. Failing-first: engine test 3 vyhry -> inventory.json obsahuje gear; UI test continue CTA. Klik-dukaz: cely cl. 7 retez az ke gearu + nasadit + bonus v resolve.
- Fronta po 21: C4 ztracene kliky, K1/K2 dungeon discoverability, D-pack; pak ITERACE 6 (overi i FF1/R1 po CONTRACT-20).
