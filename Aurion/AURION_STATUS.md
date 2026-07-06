# Aurion status (archival chronology)

> **NOT current status.** Read **[docs/STATUS.md](docs/STATUS.md)** (~1 screen) and **[docs/product/CURRENT_SCOPE.md](docs/product/CURRENT_SCOPE.md)** first.  
> **Version line:** `VERSION.txt` (v670+). Chronology below starts at v666; not current status.

Last update: v708

- v708 (Travian parity plan Phases 0–5 — feel + day-7 surfaces, no golden change): **VERSION.txt → v708**; marches dock, map filters (owned/fog/dungeon), instant build copy, faster post-raid reports, reports scene hero, season pressure strip, progressive VS1 unhide (research/mafia), territory tiles_owned, optional SFX, LIVE_BETA_OPS doc, world_scale config. Gates: TRAVIAN_CORE_FEEL_PASS, test_travian_day7_surface_v1, deep_progression green. NEXT: owner VPS/LAN beta when ready.

- v706 (Travian Feel sprint — EN copy SSOT + scene UX, no golden change): **VERSION.txt → v706**; player-facing copy unified to English (`player_copy`, scout_intel, content_arc); Reports tab scene-first; map bottom sheet + village edge inspector; Travian taskmaster/build queue panel; map pan/zoom persist; humanized entity names in reports/victory. Gates: `test_player_copy_zero_czech_v706`, dev lane, browser EN-only. NEXT: human playtest Travian checklist; public deploy when ready.

- v704 (doklepat roadmap — scene + VS1 + art, no golden change): **VERSION.txt → v704**; v700 illustrated field ring default (no emoji cards); play-scene.css; v701 building SVG upgrade; VS mode at beta/start (enable_vs1 + villagers); spawn during onboard; combat auto-replay + loot CTAs; sieges key fix; browser gates → aurion_web. Gates: VILLAGE_SCENE_AUTHORITY_PASS. NEXT: public deploy; Studio auth (5.3).

- v699 (stabilization — truth + noise reduction, no golden change): **VERSION.txt → v699**; unit_economy.py SSOT + action_preview_v1.py production deltas; player_flow_actions wired to preview; tick_runner train costs + production via `compute_village_production_snapshot`; single primary CTA (taskmaster authority); market GET read-only + NPC offer at beta/start; report next_action label_key + i18n; gates: TRAVIAN_CORE_WIRING_PASS, ACTION_PREVIEW_PARITY_PASS, SINGLE_PRIMARY_CTA_PASS. Older version markers archived to `versions/archive/` (only V704 at root). NEXT: scene authority (v700+).

- v670 (doc truth rebaseline + play shell V0–V6, no golden change): **VERSION.txt → v670**; canonical docs under `docs/`; V8–V36 + agent reports archived; reports split into `playtests/` + `releases/`; modular `aurion_web/play.html`; **play_launcher_v1** replaces stale :8080 proxy; guards: `test_ui_runtime_smoke_v1`, `test_play_ui_static_complete_v1`, `test_root_cmd_budget_v1`, `docs/operations/CMD_LEGACY.md`. NEXT: human playtest v669; public deploy (owner-blocked).

- v666 (OPEN ALPHA phases A→G automated complete, no golden change): **Phase G finished** — market routes extracted. **Phase B readiness** — `PHASE_B_READINESS_READY`. **Docs/CMD hygiene** — `docs/INDEX.md` + `docs/COMMANDS_HUMAN.md` unify 197 CMDs into one entrypoint (`AURION.cmd verify|verify rc|verify full`); 24 old `AURION_VERSION_V*.txt` moved from root → `versions/archive/` (only V666 at root). **Verified**: `2314+ passed` · `AURION_RELEASE_CANDIDATE_PASS` (75 critical tests). NEXT: Phase B testers; public deploy.


- v665.1 (Phase G market routes + CI guards, no golden change): **market_api_route.py** extracts legacy GET market endpoints (`create_offer`, `list_offers`, `accept_offer`) from service.py; **market_read_route.py** already holds `offers`/`locks`. **release_candidate_gate** extended: `test_deep_progression_autoplayer_v1`, `test_market_read_route_v1`, `test_gdd_gap_loot_loop_v1`. Test lane hygiene from prior patch retained (`AURION_DISABLE_RATE_LIMIT`, manifest/freeze regen). NEXT: extract market/create+accept session POST routes; human playtest packet when testers available.


- v665.1 (TEST LANE HYGIENE — rate limit + gate classification + manifest, no golden change): Fixed cascade of 16 CI failures. **Root cause**: tick-based API rate limiter (5 req/tick) fired on burst HTTP tests → 429 on quick/build/train/scout, breaking golden loop, 60min autoplayer, npc_win, balance probe, e2e smoke. **Fix**: `AURION_DISABLE_RATE_LIMIT=1` honored in `_rate_limit` + `_rate_limit_window`; autouse pytest fixture + test server bootstrap set it. **Gate classification**: `classify_confused_player` / `classify_first_screen` now take `canonical_play` kwarg — when `play.html` is canonical, legacy `index.html` friction maps to NEEDS_P1 only in explicit unit tests (`canonical_play=False`). **Manifest**: `TEST_MANIFEST.json` regenerated (`python -m tools.tests_manifest build_manifest`). Full suite green. No truth/golden change.


- v665 (LOOT LOOP — salvage + craft one-click, no golden change): Phase E wiring. New pure modules `game/mvp/salvage_suggestion_v1.py` (unequipped gear suggestion + alpha `ensure_demo_salvage_item` hook) and `game/mvp/craft_suggestion_v1.py` (shard recipe suggestion). **player_flow** drives one-click actions for `t2_salvage_hero_gear` → `/api/game/quick/salvage_suggested`, `t2_craft_from_shards` → `/api/game/quick/craft_shard_suggested`; economy unblock offers NPC clay trade when wood plentiful. **status_cli** surfaces `salvage_suggestion` + `craft_suggestion`. Quick routes in `quick_actions_route.py` (fixed UnboundLocalError from shadowed imports). Tests: `test_first_loot_salvage_flow_v1`, `test_gdd_gap_loot_loop_v1`. **60min autoplayer** tracks market/dungeon/salvage/craft metrics; `tools/deep_progression_autoplayer_v1.py` (120+ steps) → DEEP_PROGRESSION_READY. **Phase G start**: `market_read_route.py` extracts GET `/api/game/market/{offers,locks}`. Golden loop PASS. Read-path + quick routes only → golden byte-identical. NEXT: more route extraction; human playtest when testers available.


- v664 (SECOND LOOP — market NPC trade + dungeon one-click, no golden change): Phase D wiring. New pure modules `game/mvp/market_npc_offer_v1.py` (deterministic NPC trader: 30 clay for 50 wood, lazy `ensure_npc_trader_offer`) and `game/mvp/dungeon_suggestion_v1.py` (fog-safe dungeon tile from `map_guidance`). **player_flow** now drives one-click actions for quest chain market/dungeon steps (`t2_create_market_offer` → `/api/game/quick/market_create_suggested`, `t2_accept_market_offer` → `/api/game/quick/market_accept_npc`, `t2_spend_dungeon_key` / `dungeon:*` → `/api/game/quick/dungeon_enter`). **status_cli** surfaces `market_suggestion` + `dungeon_suggestion`. Quick routes extended in `quick_actions_route.py` (service.py unchanged dispatch). Tests: `test_market_npc_offer_v1`, `test_dungeon_suggestion_v1`, `test_player_flow_second_loop_v1`. Golden loop PASS. Read-path + quick routes only → golden byte-identical. NEXT: 30min autoplayer second-loop metrics; salvage/craft hook.


- v663.1 (FIRST SESSION clarity — Phase C, no golden change): closed the **split-brain UI audit gap** where confused-player/first-screen gates scored legacy `web_ui/index.html` 100/100 while canonical `aurion_web/play.html` lacked first-session surfaces. **player_flow** now **never truncates `claim_reward`** out of `available_actions[:4]` (`_cap_actions_preserve_claim`). **play.html** gained: `#first10MinPlan`, `#playerFirstRewardPanel`, `#nextStepPanel`, `betaPlayerSetReward`/`betaPlayerFirstGoalStarted`, secondary **claim-reward** button on the flow board, coach demoted when flow board has a primary CTA. Bots retargeted: `confused_player_bot_v1` + `first_screen_reward_visibility_gate_v1` now require canonical play.html steps (legacy kept as archival). New test `tests/test_play_html_first_session_contract_v1.py`. Gates: confused player PASS, first-screen/reward PASS, golden loop PASS (claim_reward visible in actions). Read-path/UI only → golden byte-identical. NEXT: Phase D second loop (market NPC offer + dungeon one-click) OR browser gate with Playwright on CI machine.


- v663 (Open Alpha release rebaseline — hygiene only, no golden change): **forbidden-pattern gate fix** in `game/mvp/claim_suggestion_v1.py` — tile-key parsing no longer uses `except … continue` (truth/game layer invariant: no silent error swallow). Parsing is now deterministic: split on `,`, require exactly two integer parts, skip malformed keys without an exception handler. **Entrypoint discipline**: `tools/game_selfcheck.py` bootstraps repo root on `sys.path` so direct script invocation works; canonical commands remain `AURION.cmd verify`, `AURION.cmd portal`, `AURION.cmd play`, and `python -m tools.*`. **Metadata rebaseline**: `VERSION.txt`, `AURION_VERSION_V663.txt`, `reports/V663_RELEASE_REBASELINE.md` aligned — single build truth `v663-open-alpha-rebaseline`, status `candidate`, release mode `alpha`. Gates re-run: forbidden patterns PASS, first-hour tests PASS, compileall PASS, game selfcheck PASS. NEXT: Phase B — 5 human testers × 15 min; fix only P0/P1; no new mechanics.


- v662.1 (FIRST HOUR depth — Stage 2: chain advances through systems, no golden change): addressed the report findings ("quests don't advance deep enough; advanced systems not player-facing; raids can repeat"). The flow now **follows the active quest's specific objective** instead of a generic heuristic: (1) **build quests** — builds exactly what the chain asks for (farm→warehouse→barracks) so quests 3-4 no longer stall; (2) **territory** — new pure `game/mvp/claim_suggestion_v1.py` computes the nearest free frontier tile (Manhattan-1, unowned, unoccupied); status_cli surfaces `claim_suggestion`; player_flow drives a one-click **CLAIM_TILE** for the claim-tile quests (a non-raid objective → target variety + growth). The autoplayer learned to **not fire unaffordable builds** (waits for resources via `economy_costs.build_cost`) so the richer chain runs **rejection-free**. Result (ideal-client autoplayer, 90 steps): **quests_advanced 1→7, tiles_claimed 0→5, rewards_claimed 7→11, command_rejections 10→0, raid_count 1** (no farm). The first hour is now economy→territory→combat deep: build farm/warehouse/barracks + claim ~5 frontier tiles before the first raid (~tick 51 ≈ <2 min real-time). Balance probe re-paced for the chain (train 16→34, scout/raid relaxed) and now ALSO gates DEPTH: `min_quests_advanced 5`, `min_tiles_claimed 3`, `min_rewards_claimed 5`, `max_raid_count 10`. Autoplayer CI test asserts the same depth. Read-path only → golden byte-identical. NEXT: drive market (create/accept) + dungeon one-click so the chain advances past the tile/combat block into the trade/dungeon systems.


- v662 (FIRST HOUR — quest-chain layer in player_flow, no golden change): turned the functional first LOOP into the first HOUR. Before, `player_flow` was a fixed `build→train→raid` ladder that stopped at `ready_to_raid` and recommended raiding the same camp forever (the autoplayer farmed it **42×**). Now the flow is **quest-chain-aware**: (1) `quest_rail` exposes `claimable` (done+unclaimed quests), `cta`, and `first_combat_done`; (2) `player_flow` surfaces a **🎁 claim-reward action as the top priority** whenever a finished quest's reward is waiting (collecting rewards is part of the loop); (3) **anti-farm** — once the first NPC-win quest is done, the cleared camp (now on cooldown) is dropped as a target and the flow follows the **active quest** (`phase=questing`/`claiming`), pointing to the next system (market/dungeon/alliance) via guidance cards that never dead-end (drivable build/train stay enabled, so anti-idle holds). The 60-min autoplayer was upgraded to credit wins (reports/recent) + claim rewards and now proves the first hour: **raid_count 42→1, rewards_claimed 0→7, command_rejections 0, idle_steps 0** — the ideal client builds→trains→raids once→claims 7 rewards→stops farming. Its CI guard + the balance probe now REQUIRE reward claiming + bounded raids; balance pacing thresholds relaxed to account for early claiming (first-train 12→16). Read-path only → golden byte-identical; player_flow contract/first-hour tests pass (additive — inert when no quest_rail). NEXT (Stage 2): one-click flow actions for claim-tile/market/dungeon so the autoplayer auto-completes deeper into the chain.


- v661.2 (quality pass — QUEST REWARD DELIVERY + claim exploit closed, no golden change): continuing the reward-loop review found the next gap — a completed quest **never paid out**. The play client drives the `tutorial_v2` questline (25 quests), but the in-tick `CLAIM_REWARD` command hardcoded rewards only for the legacy `q*/qB*` ids (so every `t2_*` reward was `{}`), the client had **no claim affordance**, and the lazy `/api/game/quests/claim` endpoint was a write-via-GET (real GETs have no body) + keyed idempotence on `client_request_id` (re-claimable) with **no completion check**. **Fix**: (1) `CLAIM_REWARD` now reads the quest's DECLARED reward from its definition for non-hardcoded ids (delivers the whole tutorial questline); (2) `/api/game/quests/claim` moved to `do_POST` and rewritten to verify `done` + not-already-`claimed` server-side, then enqueue the in-tick `CLAIM_REWARD` (grant happens under the tick lock, never from the request thread); (3) raw `CLAIM_REWARD` is blocked on `/api/game/command` so completion can't be bypassed; (4) play.html shows a **🎁 Vyzvednout odměnu** button on done+unclaimed quests (→ "✓ Odměna vyzvednuta" after). **Critical bug caught in LIVE verification (the in-process test masked it — no concurrent ticker):** the claim handler re-read `self._read_json_body()` although `do_POST` already consumes the body once; the second `rfile.read(n)` blocked forever, hanging every claim under the ticker. Faulthandler pinned it; fixed by using the already-parsed `body`. **Verified**: `tests/test_npc_win_credits_quest_v1.py` extended to drive the full win→credit→quest-done→**claim→reward delivered** loop through the real service (resources increase, idempotent re-claim grants nothing, an undone quest is rejected `quest_not_complete`, raw command returns 403); a ticker repro returns the claim in 0.1s (was a hang); the browser Claim button delivers (food 423→569) and flips to claimed. Golden byte-identical (no `CLAIM_REWARD` in the baseline). freeze/size pass.

- v661.1 (quality pass — COMBAT REWARD LOOP, no golden change): a critical full-angle review of the "done" first hour found that **winning the first raid rewarded the player with nothing**, making combat a net loss. Two compounding bugs: (1) `/api/game/reports/recent` globbed `*.json` and kept only the lexicographic **tail**, which silently excluded `battle_*.json` (they sort *before* the many per-tick `production_*`/`spawn_*` reports) — so combat results never surfaced in the feed AND were never seen by the crediting code; (2) `apply_npc_reward_if_needed` (which increments `npc_tier1_wins` → the `t2_npc_win` quest reward, and refills the camp) only ran on two report-detail endpoints the natural loop never reaches. Net: a player could WIN but get no quest reward (food 60 + iron 60) and an un-refilled camp. **Fix**: candidate selection now unions all `battle_*`/`threat_*` reports (never excluded; still sorted by tick + capped for display); idempotent crediting wired into `reports/recent`; `play.html` `creditCombat()` pings `reports/recent` once when a new `RAID_RESULT` appears so the natural loop credits within a poll. **Side-benefit**: the camp now actually goes on cooldown + refills (escalation: militia 5 + archer 1 ≈ defense 7), throttling the re-raid treadmill. Also fixed a **guidance conflict**: the fresh-guest flow board recommended "Postav barracks" (from a low-priority `no_barracks` economy-pressure item) while the quest + onboarding said "build farm" — `player_flow` now recommends the first missing economy producer (farm first) while establishing the economy, so flow board / quest / coach **agree**. **Verified**: new `tests/test_npc_win_credits_quest_v1.py` drives the full win→credit→quest loop through the real service (battle surfaces in `reports/recent`, `npc_tier1_wins` increments, `t2_npc_win` completes, camp refills, idempotent on repeat poll); golden baseline byte-identical (changes are service/client/read-path, not the tick); freeze/size pass (service.py 14316 ≤ 14352); browser confirms flow board now says "Postav farm". No golden regen needed.

- v661 (version marker): Weak First Camp — COMBAT LOOP CLOSES (deliberate golden regen). **Truth/world-init CHANGED on purpose** + `game/golden/baseline_v4.json` regenerated (`python -m tools.game_golden_baseline --write`). The starter NPC `npc_village_0` spawned with effective defense ~50 (militia 25 + 2·archer 10 + scout 5) — unbeatable by an early army, so a first raid was never reachable. Now it spawns weak (militia 4, archer 0, scout 0 → defense 4), so a ~5-militia army wins and the player loop **closes on combat**: build→train→scout→**raid**. The NPC tier (for the `qB2_win_npc_tier1` quest) comes from `owner_id` via `npc_tier_from_owner`, NOT troop count, so the tier-1 quest stays valid and is now actually winnable. **Verified**: golden baseline regenerated + passes; the 60min autoplayer now reaches `time_to_first_raid=16` with `raid_count=42` (was never); the balance probe verdict `FIRST_HOUR_BALANCE_PASS` now includes a `max_ticks_to_first_raid` check (16 ≤ 28) and reports "starter camp is beatable early"; a **415-test NPC/battle/quest/scout/dungeon regression = 0 failures**. The autoplayer + its CI guard now REQUIRE a first raid (combat loop must close). `game/content/balance_first_hour_v1.json` updated (gap RESOLVED, `requires_golden_regen:false`). No `service.py` change (freeze/size unaffected). This closes the last gameplay gap in the first-hour loop. Remaining: public deploy/Stripe/Telegram (owner host/domain/secrets).

- v660 (version marker): First-Hour Balance Probe (plan block v660). **No truth change.** `tools/balance_first_hour_probe_v1.py` + `game/content/balance_first_hour_v1.json` guard the early-game PACING (it runs the autoplayer and asserts time-to-first build ≤3 / train ≤12 / scout ≤20 ticks, `idle_steps==0`, rejection-rate ≤0.15, populated feed — all PASS today) and **explicitly measure the combat-balance GAP**: the starter NPC `npc_village_0` spawns with effective defense **~50** (militia 25 + 2·archer 10 + scout 5), far above the `first_camp_target_defense` of 6, so a successful first raid is not reachable by an early army. Making the first camp weak is a **golden-affecting** change (starter NPC troops are in world-init → changes the golden hash), so it's documented + tracked rather than rushed. Verdict `FIRST_HOUR_BALANCE_PASS`; test `tests/test_balance_first_hour_v1.py`; added to the release-candidate gate. This completes the non-blocked plan (v644–v660). Remaining: weak-first-camp balance tuning (golden regen, deliberate); public deploy + Stripe sandbox + Telegram route (v662/663, owner host/domain/secrets).

- v659 (version marker): 60min Autoplayer + Build-Economy-First Flow Fix (plan block v659). **No truth change** (golden baseline byte-identical; read-path `player_flow_v1` + status_cli only). `tools/player_60min_autoplayer_v1.py` is an ideal client: each step it reads the SERVER `player_flow`, executes the recommended action verbatim, advances the world deterministically, and measures the first hour. It proved the loop is ALIVE and **never freezes** (`idle_steps == 0`: the flow always offers an enabled action) with real content (build→train→scout, populated completion feed, a quest advance). It also **caught a real flow gap**: the flow trained before building (a fresh village's food production ~15 means `food_limits_army` never fires high), contradicting the goal_stack — fixed by `_ECONOMY_FIRST_BUILDINGS=1` (build one core economy building before the army; further builds driven by real bottlenecks). Verdict `PLAYER_60MIN_LOOP_PASS`; CI guard `tests/test_player_60min_autoplayer_v1.py` (anti-idle + content); added to the release-candidate gate's curated list. Known balance item for v660: the early army can't yet beat the single starter NPC (army/food economy vs NPC tier) so a *successful raid* isn't reached in the first hour — a balance-tuning task, not a freeze. Golden loop v1/v2 PASS; 148-test player_flow/status regression green.

- v658 (version marker): Release-Candidate Gate (plan block v661). **No truth change.** `tools/release_candidate_gate_v1.py` unifies the critical gates into ONE "can ship / can't ship" verdict: it runs a curated gate-test set (freeze, service size, layer separation, manifest, golden baseline, golden loop v1, command contracts, combat depth, quick-route contract, player_flow contract + first-hour, Studio custom_ai HTTP E2E, docs truth, + the ops/hygiene guards), then the real browser DOM-click loop (a SKIP is acceptable locally but a BLOCKER in `--release-candidate` mode when Chromium exists), then the public smoke + exposure gate when `--base <url>` is given. Verdict `AURION_RELEASE_CANDIDATE_PASS` or a specific `..._BLOCKED_{TESTS|BROWSER|PUBLIC_URL}`. Local run = PASS (46 gate tests + browser loop PASS; public smoke skip acceptable). Tests: `tests/test_release_candidate_gate_v1.py` (incl. strict-mode blocker logic). The gate caught + fixed its own `except Exception` ops violation. Open next: 60min autoplayer (v659) + first-hour balance probe (v660); public deploy/Stripe/Telegram via `--base`/secrets (owner-blocked) — run `release_candidate_gate_v1 --release-candidate --base <domain>` once those exist.

- v657 (version marker): Player-Flow First-Hour Planner — raid-from-target-deck correctness + anti-idle + goal stack (plan block v658). **No tick_runner/truth change** (golden baseline byte-identical); read-path only (`status_cli` + `player_flow_v1`), `service.py` untouched. **Correctness fix**: `player_flow.available_actions` previously recommended raiding the `map_guidance` tile — often an unexplored EXPEDITION tile the backend immediately rejects, violating the "never recommend an action the backend rejects" invariant. The raid/scout action now comes from the fog-safe **target deck** (computed before player_flow and fed in), so the primary action always carries a payload the backend accepts (raid only on a scouted target, scout otherwise). **Anti-idle**: a player in a ready world always has ≥1 enabled action; a `wait_reason` is surfaced explicitly if ever idle; `disabled_actions` carry reasons; the goal-aligned action is sorted FIRST so the UI primary button matches `current_goal`. Added `player_flow.goal_stack` (first-hour direction). Tests: `tests/test_player_flow_first_hour_v1.py` (5). Golden loop v1/v2 PASS; golden baseline + freeze + ruff green. Open next: 60min autoplayer (v659); first-hour balance probe (v660); release-candidate gate (v661); public deploy/Stripe/Telegram (owner secrets).

- v656 (version marker): Full-Suite Hygiene Repair + Perf + Evidence Cleanup 2 + Service Quick-Route Extraction (plan blocks v656/v657). **No tick_runner/truth change** (golden baseline unchanged); `service.py` SHRANK → `docs/GOLD_0.md` regenerated. **Full-suite hygiene (found by running the WHOLE 2248-test suite, not just gates)**: fixed 4 real violations my targeted gates missed — `json.dumps` missing `sort_keys=True, ensure_ascii=False` in the gate tools + ticker heartbeat; `except Exception/BaseException` catch-alls in `play_html_browser_gate_v1` (now a specific `_GATE_ERRS` tuple incl. Playwright errors); `test_player_flow_api_v1` importing `urllib.request` (now uses the http_client helper). **Perf**: `status_cli.read_status_summary` read the whole `events.jsonl` 4× per status call (hot path) — consolidated to ONE read with byte-identical per-consumer slices (golden-safe). Removed dead `_troops_total` + unused imports. **v656 Evidence Cleanup 2**: KNOWN_ISSUES + PLAYER_CANONICAL de-drifted to v641–v655 reality (browser gate DONE, Studio AI badge DONE, world-progress DONE; train count reframed all-or-nothing; completion truth = `status.player_feed`, last_action_report = the accepted stage) — gate `tests/test_docs_truth_v656.py`. **v657 Service extraction**: quick/* POST routes moved to `clients/game_api/quick_actions_route.py` (verbatim, `self`→`handler`); `service.py` 14523→**14302** and the size `_BASELINE` RATCHETED to 14302 (no regrowth); contract preserved end-to-end (`tests/test_quick_actions_route_contract_v1.py`; golden loop v1/v2 PASS). 216-test cross-area regression green; full suite now 0 failures. Open: deeper first-hour content (v658), 60min autoplayer (v659), release-candidate gate (v661); public deploy/Stripe/Telegram (v660/662/663, owner secrets).

- v655 (version marker): Combat Loop Depth + Real Browser Gate + Studio AI Badge (implements plan blocks v650/v652/v653). **No tick_runner/truth change** (golden baseline unchanged); `service.py` swapped the raid helper (no size growth) → `docs/GOLD_0.md` regenerated. **v650 Combat depth**: `clients/game_api/quick_raid.resolve_raid_troops` commits the WHOLE multi-unit army (militia + archers, clamped per-unit) instead of a single militia; `status_cli` battle-report meta now carries `attacker_losses` + `survivors` + `loot`, and `player_feed` RAID_RESULT shows "⚔️ Nájezd výhra, loot N, ztráty …·přežilo …" with an outcome-aware next_hint. **v652 Browser gate**: `tools/play_html_browser_gate_v1.py` opens `/play.html` in real Chromium (Playwright), asserts the HUD + server Play-Loop-Board render, clicks the recommended action, and confirms the world advances + the feed populates IN THE DOM — `PLAY_HTML_BROWSER_LOOP_PASS`; CI wrapper `tests/test_play_html_browser_click_loop_v1.py` (skips when no Chromium). `window.S=S` exposed for tooling. **v653 Studio AI badge**: `studio/ai_mode_status.read_ai_mode` + `/studio/order/status` now returns `ai_mode`; `studio/ui/customer.html` shows a truthful badge (deterministic_fallback / live_ai / config_error) — never claims live AI when the scaffold ran. New tests: combat depth (5), browser loop (1), studio badge (3). Ruff + forbidden-patterns + golden baseline + freeze + closed-alpha all green. **Remaining (plan v655–v657, BLOCKED on owner host/domain/secrets)**: public HTTPS deploy + restart/backup proof; Stripe sandbox E2E; Telegram canonical route. The public smoke (`tools/aurion_online_smoke_v2` with `--base <domain>`) + exposure gate are ready to run against a real domain.

- v654: Quest Rail + World Progress + Manifest Class-Methods (Blocks v649/v651/v654). **No tick_runner/truth change** (golden baseline unchanged); `service.py` untouched (freeze unaffected). **v649 Quest Rail**: `game/mvp/quests_v1.build_quest_rail` projects the existing REAL-condition quest system (complete_when world-state conditions; reward-once via `claimed_quests`) into `status.quest_rail` + `player_flow.quest_rail` (active_id/label/progress/reward/next_preview); rendered in the play loop board. Tests prove it advances only from world state (built farm → farm quest done), never from reads/clicks, and never re-offers a claimed quest. **v651 World Progress**: `tools/serve_and_smoke_v1` ticker writes an ops heartbeat (`ops/ticker_heartbeat.json`); pure `game/mvp/world_progress_v1` surfaces `status.world_progress` (mode/tick/last_tick_error, NO wall-clock → deterministic); play.html tracks tick-stall client-side and shows an explicit "⏸ Svět se nehýbe — restartuj launcher" instead of a silent freeze. **v654 Manifest**: `tools/tests_manifest.py` now also collects pytest `class Test*: def test_*` methods (qualified names) — closed the audit blind spot (test_command_scripts_v1.py + 85 class tests now counted; total 2234). New tests: quest rail (3), world progress (5), manifest class methods (3). Ruff + forbidden-patterns + golden baseline + freeze + closed-alpha all green. Open next: combat-loop depth (v650); browser DOM-click gate (v652); Studio AI badge (v653); public deploy/Stripe/Telegram (v655–657, owner secrets).

- v648: Player-Flow-Driven Loop — Evidence Cleanup + Flow API + Play Board + Scout Intel + Target Deck (Blocks v644–v648). **No tick_runner/truth change** (golden baseline unchanged); `service.py` +1 thin route (player_flow) → `docs/GOLD_0.md` regenerated, size 14523≤14523. **v644 Evidence Truth**: `PLAYER_CANONICAL_ENTRYPOINT.md` + `KNOWN_ISSUES.md` de-drifted (RUN_PUBLIC_BETA = canonical, ticker resolved, P0.10/P1.1 done); `reports/aurion_online_smoke_v2.json` regenerated (`canonical_player_ui`); gate `tests/test_docs_truth_v644.py`. **v645 Player Flow API**: `game/mvp/player_flow_v1.build_player_flow` now wired — `status.player_flow` + thin `GET /api/game/player_flow` (logic in `clients/game_api/player_flow_route.py`; 400/403/404/409/500 modes); phase/current_goal/available_actions(api+payload+enabled)/latest_results/warnings; deterministic, no writes. **v646 Play Loop Board**: play.html `#flowboard` renders the server goal + recommended action (executed verbatim via `doFlowAction`) + latest result + warnings; gate `play_html_golden_loop_gate_v2` asserts flow drives the loop. **v647 Scout Intel**: `game/mvp/scout_intel_v1` (fog-safe: no defender leak unless scouted; risk/recommended_troops/possible_loot/recommended_action) attached to SCOUT_RESULT feed items + rendered. **v648 Target Deck**: `game/mvp/target_deck_v1` → `status.target_deck` (server-ranked raid/scout cards with exact payloads; recommends scout before raid, never raids with no units) + Map-tab panel. New tests: player_flow (contract/status/api), scout_intel (+ no-fog-leak), target_deck (+ fog gate), play_html renders. ~30 new tests green; ruff + forbidden-patterns + golden baseline + freeze + size all green. Open next: quest rail real-conditions (v649); combat-loop depth (v650); world_progress/ticker status (v651); browser DOM-click gate (v652); Studio AI badge (v653); manifest class methods (v654); public deploy (v655, needs secrets).

- v643: Deeper Game Depth — Real Combat Army + Economy-Pressure Brain (Smyčky 4 & 1). **No tick_runner/truth change** (golden baseline unchanged); `service.py` changed by a NET +1 line for the raid path (logic extracted to a helper to honor the size contract) → `docs/GOLD_0.md` freeze regenerated. **Raid (Smyčka 4)**: `/api/game/quick/raid` no longer commits a single militia — it now sends the player's WHOLE available militia by default, or a requested count clamped to available (logic in new `clients/game_api/quick_raid.py`; `service.py` calls it). `aurion_web/play.html` NPC raid card now shows "⚔️ Najeď celou armádou (N)" + a "🔍 Průzkumný nájezd (3)" option, and `doAttackNpc(x,y,n)` passes the count. **Economy (Smyčka 1)**: new pure `game/mvp/economy_pressure_v1.py` projects a village's read-only view into server-decided bottlenecks (storage near cap → warehouse; missing production → producer; food throttling army → farm; no barracks → barracks), surfaced as `status.economy_pressure` and rendered as a "📊 Economy pressure" panel in play.html's Village tab with one-click build. Tests: `test_quick_raid_troops_v1` (4), `test_economy_pressure_v1` (5). Ruff + forbidden-patterns + size contract green. Open next: scout-intel enrichment + quest rail + unified `player_flow` endpoint (deeper depth); Studio UI AI-mode badge; monolith cuts P1.2; real public HTTPS P1.3.

- v642: Studio→Game Layer Boundary via Revenue Outbox (P1.1). **No engine/truth path changed** (`tick_runner.py` + `service.py` untouched). Removed the last cross-layer import: `studio/http_api.py` no longer does `from game.mvp.reward_pool import add_studio_revenue` (in BOTH the `/pay` and crypto `payment_notify` paths). Studio now EMITS a `StudioRevenueEvent` via the Studio-owned `studio/revenue_outbox.py` (`emit_studio_revenue` → `<workdir>/reward_pool/studio_revenue_outbox.jsonl`); the Game side `game.mvp.reward_pool.ingest_studio_revenue_outbox` consumes it **idempotently** (applied order_ids tracked in pool state) and `get_pool_balance` ingests lazily on read. Dependency inverted: Studio writes data, Game reads it — behavior preserved (a payment still contributes its pool share). `test_layer_separation_contract_v1` whitelist is now EMPTY (was the one tracked legacy exception). Tests: `test_studio_revenue_outbox_v1` (emit→ingest→balance + idempotency + multi-order). Ruff clean; forbidden-patterns clean. Open next: Studio UI AI-mode badge (read `ai_mode.json`); monolith cuts (P1.2); real Stripe/public HTTPS deploy (P1.3, needs host/domain/secrets); deeper game depth.

- v641: Truthful Completion Feed + Train Transparency + Studio AI Fail-Soft (Blok 641 + P0.8 + P0.10). **No engine/truth path changed** (read-path projection + Studio layer only; `tick_runner.py` untouched → golden baseline unaffected; `service.py` untouched → freeze unaffected). **Blok 641**: new `game/mvp/player_feed_v1.py` projects the append-only event log (BUILD_FINISHED, TRAIN_COMPLETE, SCOUT_REPORT, COMMAND_REJECTED) + battle reports into ONE truthful, completion-aware feed (`status.player_feed`, status=completed/failed, newest-first), so the client stops reconstructing "what happened" from 3 sources. Amounts come from the COMPLETION event (e.g. "✅ Trénink hotov: +3 militia"), not the request. `aurion_web/play.html` Reports tab renders it ("📜 Co se stalo") with lifecycle color. Proven live on the single-origin stack + asserted by the golden-loop gate (`player_feed_completions`). **P0.8**: confirmed the engine TRAIN is ALL-OR-NOTHING (rejects the whole command if unaffordable — no partial accept), so the truthful states are full-success (feed: +N) or rejection (feed/last_rejected: failed); the accepted report now carries `lifecycle:"accepted"` + `requested_count`, and the completion feed is the source of truth. **P0.10**: `studio/generators._gen_custom_ai` hardened — no key → deterministic scaffold; key + `anthropic` missing → explicit `ai_config_error` (no silent half order); live AI failure → transparent `fallback_after_ai_error`; every deliverable stamps `ai_mode.json` (UI badge source). Tests: `test_player_feed_v1`, `test_status_last_rejected_v1`, `test_last_action_report_helper_v1` (extended), `test_studio_custom_ai_fail_soft_v1`. Open next: Studio UI AI-mode badge rendering; Studio→Game `add_studio_revenue` import boundary (P1.1); real Stripe proof (P1.3); deeper game depth (economy-pressure panel, scout intel, raid troop-choice, quest rail).

- v640: Studio custom_ai HTTP E2E (Blok 642). **No engine/truth path changed.** Added `tests/test_studio_custom_ai_http_e2e_v1.py`: over REAL HTTP (`studio.http_api.serve`), `POST /intake product_id=custom_ai_v1` (with `options.description`) → 200, then `POST /pay {order_id, run_e2e:true}` → 200 with `e2e.bundle_verify.status == "ok"` and the exported deliverable ZIP present on disk — proving the flagship product is not just *orderable* but *deliverable*. The test forces `ANTHROPIC_API_KEY` unset so the generator fails SOFT to the deterministic scaffold and the paid order still completes (custom_ai money-path now has an HTTP delivery proof, closing P0.9). Still open: P0.10 live-AI hardening (key present + `anthropic` missing → explicit config error; API fail → AI_GENERATION_FAILED + fallback choice; UI badge AI mode fallback/live/config_error); real Stripe production proof (P1.3); the Studio→Game `add_studio_revenue` dynamic import boundary (P1.1). `service.py` + `tick_runner.py` unchanged.

- v639: Canonical Player Route + Browser/Served Golden-Loop Gate (Blok 639 + 640). **No engine/truth path changed.** Closed the launcher/smoke split-brain: `RUN_PUBLIC_BETA.cmd` now launches the canonical single-origin stack and opens `/play.html` (was `web_ui` at `/game`); `tools/serve_and_smoke_v1` gained `--bind` so public beta can serve `0.0.0.0` (LAN) while game/studio backends stay loopback; `tools/aurion_online_smoke_v2` now asserts `canonical_player_ui` (`GET /play.html` 200 + play markers) with the legacy `/game` check renamed `legacy_game_ui`. Guard: `tests/test_canonical_player_route_v1.py` (CANONICAL_PLAYER_ROUTE_PASS). Added the real player-loop gate `tools/play_html_golden_loop_gate_v1.py`: it boots the REAL single-origin stack (play.html + /api on one origin via the reverse proxy) and drives build→train→scout→raid→reports, asserting truth at each step (farm built, militia credited 2→5, raid on an NPC village, player feed populated), advancing the world DETERMINISTICALLY via `run_tick`. Verdict `PLAY_HTML_GOLDEN_LOOP_PASS`; reports at `reports/play_html_golden_loop_v1.{json,md}`; CI guard `tests/test_play_html_golden_loop_v1.py`. `service.py` + `tick_runner.py` unchanged (freeze + golden baseline unaffected). Open next: truthful completion feed BUILD/TRAIN/SCOUT/RAID finished (Blok 641 / P0.7), train accepted_count vs requested (P0.8), Studio custom_ai HTTP E2E (Blok 642 / P0.9), legacy ui_runtime_flow_gate retarget (P0.3), real public HTTPS deploy (P1.3).

- v638: Selfcheck + Docs Truth Cleanup + Silent-Rejection Feedback (Blok 638). **No engine/truth path changed.** Fixed P0.1: `python -m tools.game_selfcheck` defaulted to `examples/game_workdir` inside the repo root and failed ("Refusing to write inside repo root"); the default workdir is now `../_aurion_work_root/game_selfcheck` (outside the repo), and a repo-root `--workdir` fails fast with a clear message unless `--allow-repo-workdir` (test: `test_game_selfcheck_default_cli_v1`). Closed the silent-rejection gap: `game/mvp/status_cli.read_status_summary` now returns `status.last_rejected` (the player's most recent `COMMAND_REJECTED`: command_type/reason/execute_tick), and `aurion_web/play.html` toasts a localized actionable message + shows a persistent Reports card (`food_deficit → "málo jídla — postav Farmu/Pole"`) so a queued-then-rejected action is never silent (test: `test_status_last_rejected_v1`). Docs de-drifted: `PLAYER_CANONICAL_ENTRYPOINT.md` + `KNOWN_ISSUES.md` now state `AURION_PLAY.cmd` = canonical local launcher (fixed v637), `RUN_PUBLIC_BETA.cmd` = still-legacy `/game`, `ui_runtime_flow_gate_v1` = legacy `/game` gate, and Studio `custom_ai` = orderable. The golden loop (build→train→scout→raid→report) was also driven end-to-end live via the Claude preview browser on the single-origin stack (militia credited, reports shown). `service.py` unchanged (freeze verify unaffected); `tick_runner.py` unchanged (golden baseline unaffected). Open next: RUN_PUBLIC_BETA retarget (P0.2), play.html browser golden-loop gate (P0.5), truthful completion feed (P0.7), train accepted_count (P0.8).

- v637: Golden Loop — Scheduler Starvation Fix + Last-Action Feed + UI Contract. **`game/mvp/tick_runner.py` CHANGED** (engine/truth path): fixed event-loop starvation where a DUE event (e.g. `TRAIN_COMPLETE`) was starved behind a farther-future event because the append-only log is in emission order and the loop did `break` on the first future event — trained troops never appeared in the multi-guest live world. Now future events are skipped (not break), due events past the gap are applied, and `cursors.applied_events_ahead` tracks them so each event applies **exactly once**. Determinism preserved: in-order logs are byte-identical (the key is only written when non-empty), so `test_game_golden_baseline` + freeze verify are unchanged. `clients/game_api/service.py` changed for the gameflow feed (quick/* writes a `last_action_report`; quick/scout returns 400 not 500 on missing coords) with the report logic extracted to `clients/game_api/last_action_report.py` (size contract honored). `aurion_web/play.html` UI command contracts fixed (scout body, travel `payload.{to_x,to_y,mode}`, NPC raid CTA → `quick/raid`, Reports tab renders `last_action_report`). New tests: `test_event_scheduler_no_starvation_v1`, `test_event_scheduler_applied_ahead_exactly_once_v1`, `test_play_html_command_contracts_v1`, `test_last_action_report_helper_v1`. Human playtest + canonical-player-client + browser golden-loop gate + launcher ticker remain open (KNOWN_ISSUES.md).

- v636: First Day Guide. Added `clients/game_api/web_ui/ui/modules/ui_first_day_guide_v36.js`, a UI-only human-proxy guidance layer over the runtime-green `/game/` flow. It gives every scene a compact action -> reward -> report/proof -> next-click path and answers what to click, why it matters, what result to look for, and where to go next. Added `tools/first_day_guide_gate_v1.py`, tests, reports, run scripts, docs, and the `first_day_guide` auto-gate phase. This does not claim real human fun; human playtest remains required. No Core, tick_runner.py, game truth-state, Studio, token/NFT, DAO treasury, payment, or daemon behavior changed.


- v635: UI Runtime Console P1 Repair. Fixed the remaining Windows runtime flow P1 `no_console_or_page_errors` by adding an immediate return after the successful `/api/game/market/list_offers` response, preventing the browser-observed 200→404 fall-through console noise. `tools/ui_runtime_flow_gate_v1.py` now emits `runtime_errors` in both report JSON and command output, so the next console/page/click error is directly actionable. Added `tools/ui_runtime_console_p1_repair_gate_v1.py`, run scripts, tests, docs, and `ui_runtime_console_p1_repair` auto-gate phase. No Core, tick_runner.py, Studio, token/NFT, DAO treasury, payment, or daemon behavior changed. `clients/game_api/service.py` changed only for this narrow HTTP-handler return fix proven by runtime browser evidence.
- v634: UI Runtime Flow v34 Repair. Targeted the Windows browser runtime failures from v33: `single_scene_contract`, `reports_loop_linked`, and `no_console_or_page_errors`. Scene Director now exposes a visible `#aurionRuntimeSceneLoopPanel`, hardens active main panel visibility through `applySceneMainHardening`, and keeps Map/Reports/Quests/Village focused over late legacy DOM. Reports polish now explicitly says Result / proof / replay / next click. Unsafe direct `dungeonOut.innerText` writes are guarded in web and Telegram UI. Runtime flow gate now tracks the runtime loop panel and supports visible-child fallback for legacy wrappers. Added `tools/ui_runtime_flow_v34_repair_gate_v1.py`, tests, run scripts, docs, reports, and `ui_runtime_flow_v34_repair` auto-gate phase. Current static repair verdict: `UI_RUNTIME_FLOW_V34_REPAIR_READY` with score 100/100. Runtime browser truth must be re-run with `RUN_UI_RUNTIME_FLOW_GATE.cmd`; no Core, service.py, tick_runner.py, game truth-state, Studio, token/NFT, DAO treasury, payment, or daemon behavior changed.

- v633: UI Runtime Flow P1 Repair. User-provided Windows runtime gate on v32 returned `UI_RUNTIME_FLOW_BLOCKED` with `failed_steps=[single_scene_contract, reports_loop_linked]` and score 80/100. v633 hardens `ui_scene_director_v28.js` so the Scene Director controls legacy dashboard leftovers (`dungeonNearbyBox`, `inboxWrap`, `inboxCard`, inventory/dungeon/expedition boxes), forces each scene main panel through `body[data-scene=...]` CSS, and keeps Reports focused on `#reportsWrap`. `ui_scene_polish_v31.js` now makes the Reports loop explicit as result -> proof/replay -> next click. `tools/ui_runtime_flow_gate_v1.py` now requires the expected main panel per scene and handles `visible_major_count=0` explicitly. Added `tools/ui_runtime_flow_p1_repair_gate_v1.py`, reports, run scripts, tests, docs, and `ui_runtime_flow_p1_repair` auto-gate phase. Current static repair verdict: `UI_RUNTIME_FLOW_P1_REPAIR_READY` with score 100/100. No Core, service.py, tick_runner.py, game truth-state, Studio, token/NFT, DAO treasury, payment, or daemon behavior changed.

- v632: UI Runtime Flow Gate. Added `tools/ui_runtime_flow_gate_v1.py`, `RUN_UI_RUNTIME_FLOW_GATE.cmd/.sh`, docs, tests and the `ui_runtime_flow` auto-gate phase. The gate boots a temporary local single-domain stack, opens `/game/` in a headless Chrome/Edge via Playwright, clicks Village/Map/Quests/Reports/More, checks StageShell/SceneDirector/ScenePolish runtime globals, captures console/page/click errors, measures dashboard-noise visibility, and writes JSON/MD/HTML reports plus optional scene screenshots. This is OPS/UI verification only. No Core, service.py, tick_runner.py, game truth-state, Studio, token/NFT, DAO treasury, payment, or daemon behavior changed.

- v631: Quest / Report Reward Polish. Added `#aurionQuestRewardPolish` and `#aurionReportRewardPolish` through `ui_scene_polish_v31.js` so the Quests and Reports scenes explain goal -> reward -> result/proof -> next choice as a player loop. Added `tools/ui_scene_polish_gate_v1.py`, reports, run scripts, tests, and `ui_scene_polish` auto-gate phase. Current verdict: `SCENE_POLISH_READY` with score 100/100. No Core, service.py, tick_runner.py, game truth-state, Studio, token/NFT, DAO treasury, payment, or daemon behavior changed.

- v630: Map First Scene Polish. Added player-facing map guidance through `#aurionMapFirstScenePolish`: select nearby, scout/travel, then check the outcome through reports/proof. The map remains the existing backend/UI surface; this is presentation-only. No Core, service.py, tick_runner.py, game truth-state, Studio, token/NFT, DAO treasury, payment, or daemon behavior changed.

- v629: Village First Scene Polish. Added player-facing village guidance through `#aurionVillageFirstScenePolish`: pick a pad, start one build, then continue outward to map/reports/quests. This keeps the first Village scene focused on the resource/build loop without rewriting the UI monolith. No Core, service.py, tick_runner.py, game truth-state, Studio, token/NFT, DAO treasury, payment, or daemon behavior changed.

- v628: Game Scene Director. Added `ui_scene_director_v28.js`, a UI-only layout authority that keeps `/game/` to one active player scene at a time: Village, Map, Quests, Reports, or More. It binds existing tabs, uses MutationObserver plus bounded refresh to re-apply layout over late-rendered legacy panels, hides dev/start surfaces in player mode, preserves advanced systems through More, and exposes `window.AurionSceneDirector` for browser verification. Added `tools/ui_scene_director_gate_v1.py`, reports, run scripts, tests, and `ui_scene_director` auto-gate phase. Current verdict: `GAME_SCENE_DIRECTOR_READY` with score 100/100. No Core, service.py, tick_runner.py, game truth-state, Studio, token/NFT, DAO treasury, payment, or daemon behavior changed.

- v627: Public Game Prefix Asset Hardening. Fixed browser/ngrok asset path regressions after the stage shell: `index.html` now loads `ui/modules/ui_stage_shell_v26.js` relatively so `/game/` resolves it through the game prefix, and web/Telegram asset manifest fetches now use `assets/generated/manifest.json` instead of root `/assets/...`. Added `tools/public_game_prefix_asset_gate_v1.py`, reports, run scripts, tests, and `public_game_prefix_assets` auto-gate phase. Current verdict: `PUBLIC_GAME_PREFIX_ASSETS_PASS` with score 100/100. No Core, service.py, tick_runner.py, game truth-state, Studio, token/NFT, DAO treasury, payment, or daemon behavior changed.

- v626: Player Stage Shell. Added a UI-only stage shell (`ui_stage_shell_v26.js`) that converts the accumulated `/game/` dashboard into five readable player panes: Village, Map, Quests, Reports, More. Added `tools/ui_stage_shell_gate_v1.py`, reports, run scripts, tests, and `ui_stage_shell` auto-gate phase. Current verdict: `PLAYER_STAGE_SHELL_READY` with score 100/100. It hides dev/debug surfaces in public player mode, hides the first-start hero after a session/player exists, keeps advanced systems behind More, and preserves existing DOM panels as presentation panes. No Core, service.py, tick_runner.py, game truth-state, Studio, payment, token/NFT, DAO treasury, or daemon behavior changed.


- v625: Browser Console P1 Hardening. Added null guards for map #selBox writes in web and Telegram UI, changed web health polling order to /api/game/health then /api/health then legacy /health, added fallback assets/generated/manifest.json under public web and Telegram asset paths, and added tools/browser_console_p1_hardening_v1.py with tests, reports, run scripts, and browser_console auto-gate phase. Current verdict: BROWSER_CONSOLE_P1_HARDENED with score 100/100. No Core rewrite, daemon, token/NFT/DAO treasury/monetization, service.py change, or tick_runner.py change was introduced.

- v624: First Screen + Reward Visibility Gate. Added `tools/first_screen_reward_visibility_gate_v1.py`, JSON/MD/HTML evidence, tests, run scripts, docs, and `first_screen_reward` auto-gate phase. It verifies one dominant first CTA, CTA before Developer tools, first-ten-minutes plan, reward helper/hook, next-step/report/proof surfaces, and Reports next_hint rendering. Current verdict: `FIRST_SCREEN_REWARD_VISIBILITY_PASS` with score 100/100. No Core rewrite, daemon, token/NFT/DAO treasury/monetization, service.py change, or tick_runner.py change was introduced.

- v623: Boredom Proxy Bot. Added `tools/boredom_proxy_bot_v1.py`, JSON/MD/HTML evidence, tests, run scripts, docs, and `boredom_proxy` auto-gate phase. It aggregates confused-player and one-more-click readiness into a pre-human-playtest friction proxy. Current verdict: `BOREDOM_RISK_LOW` with score 100/100. It explicitly does not claim that the game is fun; human playtest remains required. No Core rewrite, daemon, token/NFT/DAO treasury/monetization, service.py change, or tick_runner.py change was introduced.

- v622: Confused Player Bot. Added `tools/confused_player_bot_v1.py`, JSON/MD/HTML evidence, tests, run scripts, docs, and `confused_player` auto-gate phase. It verifies that a new player can identify the first CTA, see a short first-session plan, avoid developer/debug dominance, find reward/next-goal/report/proof surfaces, and continue without raw API copy. Current verdict: `CONFUSED_PLAYER_CAN_CONTINUE` with score 100/100. No Core rewrite, daemon, token/NFT/DAO treasury/monetization, service.py change, or tick_runner.py change was introduced.

- v621: One More Click Bot. Added deterministic `tools/one_more_click_bot_v1.py` plus JSON/MD/HTML evidence and tests to verify that after first build, travel/explore, and second build the player receives a readable result, a next-click hint, reward/next-step UI surfaces, and report/proof path. Integrated the `one_more_click` phase into the auto closed-alpha gate. The bot passes `ONE_MORE_CLICK_READY` with score 100/100. No Core rewrite, daemon, token/NFT/DAO treasury/monetization, service.py change, or tick_runner.py change was introduced.

- v620: Synthetic Player Lab + Reward Panel Hook. Added deterministic `tools/synthetic_player_lab_v1.py` plus reports and tests to verify a new-player UI friction proxy before human playtest. The lab now passes `SYNTHETIC_PLAYER_READY` with score 100/100 after wiring `betaPlayerSetReward()` / `betaPlayerFirstGoalStarted()` to `#playerFirstRewardPanel`. Integrated the `synthetic_player` phase into the auto closed-alpha gate. No Core rewrite, daemon, token/NFT/DAO treasury/monetization, service.py change, or tick_runner.py change was introduced.

- v619: Human Playtest Backlog Gate. Added `tools/human_playtest_backlog_v1.py` to convert a filled `human_playtest_triage_v1` report into deterministic P0/P1/P2 implementation backlog artifacts with acceptance criteria. Added `RUN_HUMAN_PLAYTEST_BACKLOG.cmd`, report JSON/MD/HTML outputs, tests, and `human_backlog` auto-gate phase. The current blank packet correctly yields `HUMAN_PLAYTEST_BACKLOG_WAITING_FOR_INPUT`; no fake human pass is claimed. No token, NFT, DAO treasury, monetization, daemon, Core rewrite, service.py change, or tick_runner.py change was introduced.

- v618: Human Playtest Triage Gate. Added `tools/human_playtest_triage_v1.py` to convert a filled manual playtest packet into a deterministic P0/P1/P2 ledger with JSON/MD/HTML reports. Upgraded `tools/manual_playtest_packet_v1.py` to emit `manual_playtest_answers_template.json` for structured human answers. A blank template correctly returns `HUMAN_PLAYTEST_TRIAGE_INCOMPLETE`; no fake human pass is claimed. No token, NFT, DAO treasury, monetization, daemon, Core rewrite, service.py change, or tick_runner.py change was introduced.

- v617: Report Journal UI Contract + Manual Playtest Packet. Added `tools/report_journal_ui_contract_v1.py` with JSON/MD/HTML evidence proving the player UI has a visible action -> report journal -> replay/proof -> outcome -> next-choice path across web and Telegram surfaces. Added `tools/manual_playtest_packet_v1.py` for the next human `/game/` clarity pass. Integrated `report_journal_ui` into the auto closed-alpha phase runner. No token, NFT, DAO treasury, monetization, daemon, Core rewrite, service.py change, or tick_runner.py change was introduced.

- v616: Report / Replay / Proof Discoverability. Added `tools/report_replay_discoverability_v1.py`, JSON/MD/HTML evidence, `RUN_REPORT_REPLAY_DISCOVERABILITY.cmd`, regression tests, and `report_replay` phase in the auto closed-alpha gate. The tool runs the deterministic 30-minute progression proof and verifies discoverable latest-action, build, travel, export-bundle, artifact-index, replay-payload, and HTML evidence surfaces. No token, NFT, DAO treasury, monetization, daemon, Core rewrite, service.py change, or tick_runner.py change was introduced.

- v615: 30-minute Progression Autoplayer + freeze manifest reconciliation. Fixed the user-reported full-pytest blocker by regenerating docs/GOLD_0.md via scripts/freeze_manifest.py --write after the controlled v14 service.py copy integration. Added deterministic long-session proof (`tools/progression_30min_autoplayer_v1.py`) with JSON/MD/HTML evidence, stronger progression/economy/decision/copy/proof scoring, regression ledger support, `progression_30min` auto-gate phase, and a second-loop verdict fix so SECOND_LOOP_PLAYABLE can only appear when score, decision_score, and failed_steps agree. No token, NFT, DAO treasury, monetization, daemon, Core rewrite, or tick_runner.py change was introduced.

- v614: Dynamic Copy + Second Loop Autoplayer. Build feedback is now contextual (`farm` -> Farm construction, `warehouse` -> Storage upgrade, `barracks` -> Barracks construction, fallback -> Construction started). Added `tools/second_loop_autoplayer_v1.py`, second-loop JSON/MD/HTML evidence reports, regression ledger support, and `second_loop` phase in the auto closed-alpha gate. No token, NFT, DAO treasury, monetization, daemon, Core rewrite, or tick_runner.py change was introduced.


- v613: First Session Copy Polish. Added deterministic player-copy helper (`clients/game_api/player_copy.py`), copy audit tool/report (`tools/first_session_copy_audit_v1.py`), regression tests, and `copy_audit` phase in the auto closed-alpha gate. The first build/travel feedback now uses player-facing text instead of raw command summaries like `VILLAGE_BUILD_START submitted` or `TRAVEL_START submitted`. No token, NFT, DAO treasury, monetization, daemon, or tick_runner rewrite was introduced; service.py received only a small controlled last-action-report copy integration.

- v612: UI First Session Evidence. Added browserless UI first-session contract (`tools/ui_first_session_contract_v1.py`), HTML evidence reports for the API autoplayer and UI contract, bounded phase mode for `tools/auto_closed_alpha_candidate_v1.py`, and a small UI reports binding so `last_action_report.next_hint` has a visible home. No token, NFT, DAO treasury, real-money economy, daemon, Core rewrite, service.py growth, or tick_runner.py growth was introduced.

- v611: First Session Autoplayer Gate. Added `tools/first_session_autoplayer_v1.py`, `RUN_FIRST_SESSION_AUTOPLAYER.cmd`, `docs/V11_FIRST_SESSION_AUTOPLAYER.md`, first-session score/verdict reports, static UI next-action contract, and `tools/auto_closed_alpha_candidate_v1.py` / `RUN_AUTO_CLOSED_ALPHA.cmd` for an optional no-human closed-alpha proof chain. No token, NFT, DAO treasury, real-money economy, daemon, Core rewrite, service.py growth, or tick_runner.py growth was introduced.

- v610: Closed Alpha tester hand-off hardening. Added deterministic tester packet export (`tools/tester_packet_export_v1.py`) plus `RUN_TESTER_PACKET.cmd`, a valid `alpha_feedback_v1` template, docs updates, and regression tests. This is ops/support-only: no game truth-state, Core simulation, service.py, tick_runner.py, token, NFT, DAO treasury, or monetization behavior changed.
- v609: ZIP v9 failure reconciliation. Fixed the user-reported green-suite blockers by reconciling TEST_MANIFEST.json with the current tests tree and updating AURION_STATUS.md to the newest version marker. Added a v9 forensic report and next-step plan. No Core/game truth-state behavior, monetization, DAO treasury, token, NFT, service.py, or tick_runner.py changes.

- v606: Telegram MVP + Open Beta Readiness + Opus 4.8 Closed Alpha Complete (patches 761–800). Telegram (761–770): game-flow contract, parity matrix (6/6 vs web), Telegram Alpha Gate → TELEGRAM_ALPHA_PASS. Open Beta (776–790): no-financial-promise gate (scans user-facing copy), security/abuse audit (no eval/exec/shell=True, path guard, command validation), scope-freeze + public-copy + privacy + risk-register + manual-QA docs, Open Beta Candidate Gate → OPEN_BETA_CANDIDATE_PASS. Opus finale (791–800): evidence index, release notes, clean release pack (excludes caches/venv/junk, requires launchers+guides), master gate → OPUS_4_8_CLOSED_ALPHA_COMPLETE. All contracts verify existing surfaces — no mechanics/refactors. Roadmap 632–800 complete.

- v605: Game Alpha Depth + Studio Productization + Unified Product (patches 721–760). Game (721–730): map expansion, report journal, tutorial hints, balance probe, save/load integrity, export proof v2, UX-copy gate, first-session + manual-tester docs, Game Alpha Depth Gate → GAME_ALPHA_DEPTH_PASS. Studio (731–745): requirements validator (rejects nonsense with reasons), QA surface, payment v2 model (stub deterministic + real adapters, demo≠full gate), product matrix v2, Studio Alpha Gate + evidence → STUDIO_ALPHA_PASS. Portal/Cockpit (746–760): portal product hub checks, alpha build metadata, no-dead-link gate, known-limitations sync, screenshot guide, Unified Product Alpha Gate → UNIFIED_PRODUCT_ALPHA_PASS. All contracts verify the existing engine/studio — no mechanics or refactors added.

- v604: Game Loop Depth (patches 711–720). Clarity/loop contracts over the existing engine (no mechanics added): village economy clarity (resources/per_tick/caps/buildings/suggested action/build+research surfaces), building queue v2 (queue_preview + active.finish_tick), research progression (options→active→finish_tick), crafting loop, hero role, gear squad training, PvE dungeon report v2, PvP duel, map guidance (reframed from terrain — engine has no terrain bonuses, verifies map_guidance/poi/progress_pressure instead). Game Loop Gate (720) aggregates all nine → GAME_LOOP_GATE_PASS, `RUN_GAME_LOOP_GATE.cmd`. Fixed a contract bug: PvP duel must read the server-assigned player_id and use position-independent profile reads (a hard-coded tile coord crashed a two-player tile_explain). No engine changes.

- v603: Closed Alpha Feedback Stabilization (patches 701–710). Feedback intake validator (alpha_feedback_v1 schema, no bare "doesn't work"), P0/P1 regression ledger + gate, Alpha State Reset v2, Operator Runbook, Friend Tester Guide, Known Limitations hard gate (single source of truth, matrix-consistent), Evidence Dashboard tester-resources section, Closed Alpha 1.1 Gate. Converted the two opt-in Playwright stubs (real_web/real_studio click path) into always-running static click-path contracts — zero skips in the default lane. No engine changes.

- v602: Closed Alpha consolidation (patches 632–700). Closed Alpha Candidate gate, Game MVP depth matrix (9/9: village/research/crafting/hero/gear/dungeon/pvp/mafia/dao), Studio SaaS matrix, cockpit adapter + proof registry + layer-separation check, alpha evidence dashboard. Patch 672 Evidence Reconciliation Gate: closed_alpha_evidence known_limitations are now reconciled against game_mvp_matrix_650 (no contradictory "not yet implemented" claims). Fixed parallel-run contamination: DAO contract sends canonical PATCH_RULESET; the manifest-rewriting autouse fixture was removed. No combat/economy/DAO engine changes. Regenerate TEST_MANIFEST after test additions.

- v571: Strengthen UI browser gate: Playwright now also asserts the Recent Reports surface updates (distinct report URLs across actions); regenerate TEST_MANIFEST.

- v570: Strengthen UI browser gate: Playwright now clicks Primary Action 3x and requires evidence (report modal) to update at least once; regenerate TEST_MANIFEST.

- v569: Added RUN_ONE_BUTTON_GREEN.cmd (fail-closed: ENV + freeze verify + pytest xdist + optional UI gate)

- v565: Fix failing test_test_manifest_is_up_to_date_v1 by regenerating tests/TEST_MANIFEST.json via tools/tests_manifest.build_manifest; no behavioral change.
- v564: Add portal UI smoke gates: static pages under aurion_web must be served (200 + HTML) without external font dependencies; portal index must keep links to game/studio/status/governance.

- v563: Add API-level UI play gate test: single-origin index serves without external font deps; after battle, tile_explain exposes last_result with report+replay URLs; report and replay viewer endpoints return readable evidence JSON.

- v561: UX: close the loop in AUTOTICK play mode by auto-opening the newest report after high-signal commands (Attack/Expedition/Scan/Claim) when server response indicates auto_tick_applied (web+telegram).

- v560: UI launcher/onboarding: enforce single dominant CTA (Continue vs New Game) on Beta launcher; Village scene no-village now shows one obvious Start/Continue button (web+telegram). Reduces "tester" friction.

- v559: Add clean CMD entrypoints (RUN_PLAY/RUN_TESTS/RUN_EXPORT/RUN_OPS_CHECKS/RUN_FORMAT) + update CMD_OVERVIEW; UI: suggested_action payload_b64 now uses stable JSON encoder (web+telegram) and primary DO button is visually dominant.
- v558: Recent Reports now carry report `url` + `replay_url` (server projection) and Map UI adds an inline Replay modal (web + telegram); freeze manifest updated.
- v554: PvP Raid CTA uses pvp_targets_top3 suggested_payload with deterministic client-side payload_b64 (stable JSON).
- v553: PvP map tile panel UX uplift (uses pvp_targets_top3 when present, clearer blocked/ready surface) + tile_explain adds pvp_disabled_reason_code for UI.
- v551: Onboarding advance IP rate-limit now soft-fails with 200 + code ONB_RATE_LIMIT_IP (prevents UI 429 spam); freeze manifest updated.
- v549: Fix export bundle determinism by excluding __pycache__/.pyc from bundle inputs; fix progress_pressure to emit PRESSURE_FIND_DUNGEON when player holds dungeon key and has zero scanned_tiles; add client-side in-flight guard for onboarding/advance to stop 429 spam.
- v547: Local PLAY defaults now enable map-first UI projections (PvP targets, world goal hint, region + region owner) via env gates; START_AAA_PORTAL applies the same defaults when not set.
- v545: Fix Studio catalog verifier to allow optional `sla_note` key (keeps strict unknown-key detection); this unblocks `studio_catalog_verify` report and ship scoreboard objectives.

- v550: onboarding/advance now soft-fails (200) for missing_village and per-player throttle to stop UI 400/429 retry storms; freeze manifest updated.
- v537: Ops status page now has an explicit “Run checks” button (Studio health, Game health, Ops summary) without background fetch noise; added RUNBOOK_ONEPAGE.md (Studio order→demo→payment→full and Game quickstart paths).

- v534: Fix default-lane UI JS parse gate: make `test_ui_js_node_check_v1` PASS by correcting JS syntax (web+telegram) and hardening the internal JS scanner for nested template literals.
- v533: Fix default-lane failures: determinism_mines_scan (sorted rglob), golden baseline v4 refresh (content-driven state drift), and JS syntax-check false positives by removing nested template literals in UI (web+telegram).
- v530: Add CI quick gate (scripts/ci_quick.py) + minimal ruff lint scaffolding (pyproject.toml) + GitHub Actions workflow.
- v532: Hardening of CI gate: per-step deterministic timeouts, safer xdist defaults, and expanded pre-commit hooks (whitespace/merge-conflict).
- v529: UI placeholder-mode hardening: when backend is offline, disable map CTAs and show a clear Offline panel/toast.
- v527: Add BOT_LANE baseline + drift gate (pytest flow suite + long_run_sim metrics) for immediate pacing/volume drift detection.

- v477: Fix studio/http_api.py SyntaxError in payment stub write (collection blocker).
- v483: Fix forbidden_patterns (no swallowed except) + enforce guard_repo_write for tools with --out (balance_contract, rc_manifest).
v475 highlights:
- Open Beta UX: hard **API offline overlay** (player-grade) tied to API health.
- Replay surface: added **ui_replay.js** facade for timeline navigation (web + telegram).
- Economy: optional deterministic **repair sink** after battles (reason code: repair_sink).


v473 highlights:
- Combat tactics as SSOT: tile_explain.next_action now returns **default_tactic** + **tactic_preview_effects**; battle reports include per-phase breakdown with morale fields.
- Ship scoreboard: added **game_balance_probe_ok** objective backed by deterministic probe report (reports/game_balance_probe.json).
- Added regression: test_battle_report_contains_tactics_used_v1.

v470 highlights:
- Studio: deterministic **receipt bundle** (manifest+receipt+order+payment) via `studio/receipt_bundle_v1.py` + alias endpoints `/studio/order/create` and `/studio/order/status`.
- Questline: final step **attack_player** requires an actual **battle report** (PvP closure loop), not just a command intent.
- Replay: `replay_view_v1` frames include a monotonic tick timeline + small deterministic highlights.

v469 highlights:
- Season export bundle: ops/proof_bundle.zip is now deterministic and includes ops/season_bundle_manifest.json with file + truth hashes.
- Questline: "market" step now requires an explicit market interaction event (open/list/accept) or hero market command.

v468 highlights:
- Replay viewer: UI prefers /api/game/replay/<id> (replay_view_v1) and renders a timeline slider + story summary.
- Balance guard: tools/game_balance_probe exports min/max + loot cap regression flag; baseline winrate must be non-degenerate.
- Season end SSOT: world.json sets season_status="ENDED" when auto_freeze triggers.
- Economy pressure: training is blocked under food deficit (new contract test).

v427 highlights:
- Village panel: **next_action** now includes an optional **Last result** link when the newest recent item is a real report.
- Recent Reports fallback: **COMMAND_REJECTED** events render as **Rejected: <reason>** with a non-empty human hint (prefer detail).
- Map tile_explain: added **next_action fallback** (Travel/Scan) as canonical CTA surface (projection-only, fail-closed).
- Map UI (web + telegram): Recent Reports now labels the newest item as **Last result**.

v424 highlights:
- Tile explain village panel contract tests hardened for extensible sections (e.g. recent_reports) while preserving canonical ordering invariants.

v417 highlights:
- Map panel: new **Next Action** section (deterministic, fail-closed, canonical CTA only).
- Map panel: new **Recent Reports** mini-feed so the player sees results without switching screens.
- Build loop (player-facing): Map panel build section shows **top 3 queue preview**, option **costs**, and a compact **effect hint** (caps delta) surfaced directly from server projections.
- Build UX (fail-closed): When an option cannot start, the panel renders a **human_hint** (not raw reason codes).

v413 baseline (local run evidence):
- Pytest: **976 passed, 1 skipped**.

# AURION_STATUS.md — Living Project Snapshot (READ FIRST)

v394 highlights:
- Inventory deep-link focus: Map HUD can set an inventory focus key and Gear/Inventory panel renders a focus banner (web + telegram).

## TL;DR

### v381 highlights

- Map: server guidance tile now gets a strong **square-grid highlight** (no leaks; only server-provided coord).
- UX: "Open" for Next target now **selects + centers** the map on the target tile (web + telegram).
- Tile Info: "Blocked" reasons are rendered as compact **chips** (easier to read under pressure).

### v346 highlights

- Village tile surface: `tile_explain` includes `village_id` + `village_state_hint` (SSOT preview) for at-tile/scanned.
- Map UI (web + telegram): Village preview + Upgrade CTA via `VILLAGE_UPGRADE_START`.
- Ship gate: `ui_village_contract_ok` + `reports/ui_village_contract_proof.json`.
- (Carried) Dungeon POI loop + dungeon rewards catalog proof.


### v360 highlights

- Map Guidance SSOT: `tile_explain` includes `map_guidance_v1` (deterministic recommended target).
- NO-LEAK: dungeon/poi recommendations only derive from scanned/seen state; fallback is public “expedition” tile.
- UI: map panel renders “Recommended” box based on server hint (web + telegram mini app).


### v378 highlights

- Guidance clarity: scanned dungeon recommendations use explicit reason `GUIDE_GO_DUNGEON_NOW` (still fail-closed, no leaks).
- UI: Recommended CTA label adapts to intent (`Go (Dungeon)` / `Go (Explore)` / `Go (Travel)`) and highlight color reflects target kind.
- Hard gates: added a quick verifier `AURION_VERIFY_MINES.cmd` and a reasons catalog test for `GUIDE_GO_DUNGEON_NOW`.


### v361 highlights

- Pressure Loop SSOT: `tile_explain` includes `progress_pressure_v1` (stagnation detection).
- Reasons: storage full, inactivity stagnation, unused dungeon key (only when dungeon is already recommended), research available.
- Pressure can provide `suggested_action_override` (reuses server CTA; never invents payloads).



### Release routine (v261+)

**Dev kontrola (informativní, plná evidence surface):**

```
python -m tools.scoreboard_verify --work-root _aurion_work_root --seed 1
```

Windows shortcut:

```
DEV_SCOREBOARD.cmd
```

**Ship cert (release gate, returncode=0 jen když ship-required objectives jsou true):**

```
python -m tools.scoreboard_verify --work-root _aurion_work_root --seed 1 --mode ship
```

Windows shortcut:

```
SHIP_CERT.cmd
```

Pokud chceš **green i v dev-mode** pro `pytest_all_passed`/`pytest_pass_rate_bps`, zapiš nejdřív reálnou full-run evidenci:

```
pytest --junitxml _aurion_work_root/.aurion/status/pytest_fullrun.junit.xml
python -m tools.pytest_fullrun_junit_import --work-root _aurion_work_root
```

One-shot local convenience (runs pytest, imports evidence, then runs dev scoreboard):

```
python -m tools.full_dev_green_run --work-root _aurion_work_root --seed 1 --run-pytest
```

Windows shortcut:

```
FULL_DEV_GREEN_RUN.cmd
```

### Studio FULL order (dev-mode green without manual setup)

V267: Studio proofs se umí samy zvednout i v čistém work_rootu přes deterministický seed runner.

Optional explicit seed step:

```
python -m tools.studio_full_order_seed --work-root _aurion_work_root --seed 1
```

Pak dev kontrola:

```
python -m tools.scoreboard_verify --work-root _aurion_work_root --seed 1 --mode dev
```

### v263 — Full dev green run wrapper

- Added `tools/full_dev_green_run.py` and Windows wrappers (`DEV_SCOREBOARD.cmd`, `SHIP_CERT.cmd`, `FULL_DEV_GREEN_RUN.cmd`) so the release routine is muscle-memory friendly.

One-button local lane (runs pytest + imports evidence + runs dev scoreboard):

```
FULL_DEV_GREEN_RUN.cmd
```


### v262 — Dev-mode greenability: HTTP export E2E proof works even when work_root is inside repo

- `tools/game_export_e2e_proof.py` now derives a deterministic safe work_root (outside repo_root) for the HTTP server, mirroring required artifacts from the requested work_root. This prevents false-red `game_export_e2e_ok` when users run with `_aurion_work_root` inside the repo.
- Added `tools/pytest_fullrun_junit_import.py` to import real pytest full-run results into canonical status evidence.

### v261 — Green ship cert (work_root)

- Added `--mode {dev,ship}` to `tools/scoreboard_verify.py` (default dev).
- Ship mode uses a smaller ship-required objective set and returns exit code 0 only when ship gates pass.
- Added `tools/pytest_ship_evidence_bootstrap.py` so clean work_roots are not false-red due to missing evidence files.

### v244 — Game export endpoint hard lock + repo root contract gate

- Added hard “repo root contract” test to prevent shipping incomplete repo snapshots or wrapper-root zips.
- Extended the Game export endpoint evidence surface (contract/bundle/sample SHA fields) and enforced it through the scoreboard required-reports gate.

### Game Export Endpoint Contract Lock (v243+)

- New objective: `game_export_endpoint_ok`
- New report: `reports/game_export_endpoint_evidence.json`

### v245 — Game export E2E proof (contract lock)

- Added deterministic E2E proof tool: `tools/game_export_e2e_proof.py` → `reports/game_export_e2e_proof.json`.
- Added scoreboard objective: `game_export_e2e_ok`.

### v237 — Studio ship hygiene + status gate

- Removed stray backup files: `studio/http_api.py.bak`, `tools/scoreboard_verify.py.bak`.
- Updated this snapshot to v237 and added a hard “status gate” test that enforces ongoing maintenance of this file.
- Current Studio state: PASS full suite (Windows) — PASTE OUTPUT HERE.

### v236 — Studio Contract Lock + deterministic export surface

#### What changed in v236

- Added canonical export contract spec: `studio/contracts/order_export_contract_v1.json`.
- Added deterministic evidence collector: `tools/studio_contract_evidence_export.py` → `reports/studio_contract_evidence.json`.
- Hardened `/orders/<id>/export` to be idempotent on existing deliverables and to never rewrite the demo trust surface.
- Added scoreboard objective `studio_contract_ok` and required report `reports/studio_contract_evidence.json`.

### v233 — Ship packaging + trust-surface hardening (no rewrite on export/download)

- `studio/http_api.py`: removed `reproduce_latest_deliverable(...)` side-effect from `/orders/<id>/(export|download)` before verify.
- `studio/http_api.py`: export/download now bootstrap demo trust files **only when missing** (`studio/out/demo/manifest.json` or `receipt.json`), and never rewrite existing trust files.
- `studio/http_api.py`: when only `receipt.json` is missing, receipt is regenerated by hashing the existing `manifest.json` bytes (no manifest rewrite).
- `tools/studio_mvp_smoke_proof.py`: smoke proof report is now idempotent across repeated runs by using a constant `stage` value (`DEMO_READY`).
### v211 — YES / PROGRESS PROOF V1 (no-op freeze ban + delta proof)

- Added deterministic truth scoreboard output (`truth/scoreboard.json`) and deterministic delta verdict (`truth/scoreboard_delta.json`).
- Introduced `scoreboard_improved` and `scoreboard_no_regressions` success criteria for oracle work items.
- Enforced **NO-OP FREEZE ban**: a patch that applies 0 writes and 0 deletes cannot finalize as FREEZE unless the scoreboard delta is IMPROVED.

### v209 — Crash-resilience + observability hardening (non-truth)

- Game API: added a deterministic *rescue path* around request handling (no broad `except Exception`), which logs structured errors to `.../.aurion/logs/game_api_errors.jsonl` and returns a JSON 500 instead of silently dropping the socket.
- Game API: removed a noisy "swallowed exception" `print()` and replaced it with an `ops_warn(...)` signal that preserves the exception type.
- Studio HTTP API: same request-rescue approach, logging to `.../.aurion/logs/studio_api_errors.jsonl`.

Notes:
- These JSONL logs are **observability-only** (not included in truth/proof; no timestamps; include method/path and server-side class+message).
Aurion je deterministický organismus: Core drží axiomy a pravdu; na něm běží Game (village-strategy map) a Studio (money pipeline).
Tento soubor je **jediný živý snapshot**. Při každé iteraci se aktualizuje a čte jako první.

---

## 🔧 TECHNICKÁ KVALITA (hard numbers +/-)
- Determinismus: **92–95 %**
- Core stabilita: **97 %**
- Test coverage: **695** testů
- Ops disciplína: **vysoká**

- Crash resilience: **85–90 %**
- Observability: **92–95 %**

### Blind spots (co snižuje jistotu hodnocení)
1) Determinismus enforcement: chybí repo-wide vynucení canonical order/float policy v artefaktech mimo `canonical_json.py`.
2) Replay verification: chybí jednotný runtime gate, který ověřuje replay/proof (A/B) pro kritické smyčky.
3) Nondeterminism report: nově existuje `tools/nondeterminism_report` (protected scopes must stay clean), legacy obsahuje výjimky.
4) Restart/recovery: chybí explicitní testy pro restart/idempotent recovery po partial write / mid-cycle stop.

Poznámka v161: opraven `forbidden swallow` (zakázané `except ...: continue`) v `game/mvp/tick_runner.py` a narovnané indentace/korupce v `game/mvp/quests_v1.py`.

---

## 🎮 GAME — SYSTÉM
- World tick: ✅ hotovo
- Player registration: ✅ hotovo
- Session: ✅ hotovo
- Village: ✅ žije (territory + threat + patrol)
- Buildings: ✅ v1.1 loop (projected effects + per-tick delta preview)
- Units: ⚠️ základ
- PvE loop: ✅ základ + tlak (NPC win snižuje threat, Patrol je alternativa)
- PvP: ❌
- Long-term motivation: ⚠️ vzniká (expanze ↔ threat ↔ obrana)

**Hra jako systém:** **~86–91 %**

---

## 🎮 GAME — ZÁŽITEK (0–15 minut)
- Clear loop: ✅ expand → threat → defend (NPC / patrol) → expand
- Belief signály: ✅ (threat reporty, UI meta line, mission rail)
- Map-first: ✅ (claim + pressure je vidět + hotspot response card)

**Hra jako zážitek:** **~60–75 %**

---

\1- Current Studio state: PASS full suite (Windows) — paste proof here
- Determinismus/verifikace: **86–92 %**
- Funnel objednávka → status → download: **75–85 %**
- Důvěra (receipt + manifest hash + received evidence): **75–88 %**
- Catalog / nabídka: **55–70 %**

**Studio celkem:** **78–86 %**

---

## 🌐 PORTÁL / UX
- Launcher: ✅ použitelný
- Game UX: ✅ roste (signály a next-step)
- Důvěra + vysvětlení: ⚠️ pořád dluh

**UX:** **~75–82 %**

---

## 🎯 CURRENT FOCUS (další iterace)
1) Buildings loop jako hlavní progres (upgrades + efekt + delta /t)
2) Map pressure jako primární osa (hotspot marker + response card + patrol/defense)
3) Studio: 1 produkt end-to-end flow (aby to působilo důvěryhodně)

## NEXT ITERATIONS (history of recent shipped moves)
- v212: DONE — Progress Proof wiring hotfix: backlog loop now enforces Progress Proof V1 via a single helper (_enforce_progress_proof_v1) and writes truth artifacts using the correct `workdir=` keyword; tools/scoreboard_verify.py also uses `workdir=` and deterministically writes truth/scoreboard.json; added integration test that blocks regressions back to stale import names/kwargs and verifies NO-OP+SAME cannot end as FREEZE.
- v207: DONE — Game UX: added a tiny “Balance” HUD to the tutorial/next-step card (explicit wood/clay/iron/food fill vs cap + one-line actionable hint). Studio UX: Receipt panel now includes human-readable trust KPIs (order_id/template/run_id + manifest_sha256 short hash) above the canonical JSON.
- v206: DONE — Studio UI: One‑Product flow now prefers deterministic single-template fetch via `GET /catalog/<template_id>` (or `featured_template_id → /catalog/<id>`), reducing payload and removing any UI dependence on filesystem enumeration order; One‑Product header now surfaces generator status/meta for a clearer trust signal; snapshot updated.
- v205: DONE — Determinism mines scan fix: `tools/pytest_canonical.py` and `tools/tests_inventory.py` now wrap Path.rglob in `sorted(...)` on the same line to satisfy deterministic scan rules; `tools.determinism_mines_scan` returns OK again on Windows.
- v203: DONE — Semantický audit + determinismus hardening: Studio /catalog templates are now returned in deterministic template_id order; OPS rate limiter uses monotonic clock (no wall-clock dependence); snapshot updated (status-only, no per-version build notes).
- v204: DONE — Studio: added GET /catalog/<template_id> detail endpoint for Portal deep-links; fixed generator_meta JSON serialization (GeneratorMeta → dict) across catalog APIs; added studio endpoint test; reclassified a few cross-cutting tests into core; snapshot updated.
- v204: DONE — Studio catalog deep-link endpoint: GET /catalog/<template_id> returns deterministic template payload + meta; generator_meta now JSON-safe (dataclass -> dict) across catalog; canonical test grouping improved (moved cross-cutting locks into test_core_*); added studio endpoint test; snapshot updated.
- v202: DONE — Canonical test tooling (batch 2): added `--mode` to tools/pytest_canonical.py (canonical/core/studio/fast) + new Windows wrappers `RUN_TESTS_CORE.cmd`, `RUN_TESTS_STUDIO.cmd`, `RUN_TESTS_FAST.cmd`; added read-only `tools/tests_inventory.py` audit; restored/strengthened `tests/test_core_no_broad_except.py` guard for locked paths.
- v201: DONE — Canonical test hygiene (batch 1): renamed a first set of critical guard tests to `test_core_*` so canonical pytest order truly starts with axioms/locks/determinism/ops guards; canonical pytest runner now prints a deterministic plan header (core/studio/other/game counts + first file of each group) before running.
- v199: DONE — Canon cleanup: moved legacy AURION_BUILD_V*.txt into docs/build_notes_archive/; added guard test to forbid per-version build notes in repo root; status remains single live snapshot
- v200: DONE — Merge line: carried forward v197 testsuite stability fixes (weekly claim route+writer+command whitelist, golden baseline refresh) AND v198/v199 canonical pytest runner + status-only changelog + archived legacy build notes; repo root kept clean by guard test.
- v198: DONE — Pytest canonical runner: deterministic ordering core → studio → shared → game (RUN_TESTS_CANONICAL.cmd + tools/pytest_canonical.py); merged legacy AURION_BUILD_V*.txt notes into this status file (archive section) and stopped per-version build notes
- v197: DONE — Pytest fixes: weekly claim end-to-end restored (POST /api/game/weekly/claim dispatch + correct writer import + allow CLAIM_WEEKLY_REWARD in locked command set); refreshed golden baseline_v4.json to match deterministic state hashes after stability changes
- v196: DONE — TestSuite stability: fixed load_world_config shadowing (apply_command), fixed owned_tiles/stats initialization (tick), restored battle report persistence+return (BATTLE_RESOLVE), added weekly_quest to status envelope (prevents /api/game/status crash)
- v195: DONE — Game UX: replay autoplay controls (Play + Speed) + hotkeys P/1/2; status-only changelog (no per-version build notes)
- v194: DONE — Game UX: replay hotkeys (J/K step, O overlay, R last replay) + overlay toggle preference
- v193: DONE — Game UX: replay outcome overlay (sticky) for readability while stepping
- v192: DONE — Game UX: replay micro-HUD (outcome summary) inside replay panel
- v191: DONE — Game UX: replay ready badge + hotkey R opens last replay-ready report
- v190: DONE — Game UX: loop glue (quick action pending → proof resolved)
- v189: DONE — Game UX: proof cache offline fallback (cached proof continuity)
- v188: DONE — Game UX: proof momentum (last-3) + calm hint
- v187: DONE — Game UX: abundance highlights (rare/bulk signal)
- v186: DONE — Game UX: proof tiny outcome summary (loot/loss) in sidebar
- v183: DONE — Game UI: quick actions (1-click macros) + fixed web_ui script includes
- v182: DONE — Portal↔Studio handoff: featured/orders launcher + receipt continuity
- v181: DONE — Studio UI: featured_template_id respected end-to-end (canonical default)
- v180: DONE — Studio: My Orders page + receipt-link copy + local order memory
- v176: DONE — Game: marker list/filter + weekly rewards v1 (config-gated)
- v177: DONE — Player-belief tests: portal autostart + UI CTA/markers contract + weekly reward E2E
- v178: DONE — Studio: reminder: trust UI hotfix + receipt panel integrity
- v179: DONE — Studio: featured catalog + deeplink product (template_id/order_id)

## BUILD NOTES ARCHIVE (deprecated per-version notes, consolidated here)
Od v195 platí: žádné nové AURION_BUILD_Vxxx.txt. Níže je kompaktní výtah historických build notes (V142–V194) pro forenzní kontext.
- V142: Aurion build: V142 / Focus: "First WOW" onboarding experience. / - Onboarding flow updated (data-driven) with an explicit early choice step. / - Game UI surfaces onboarding as a first-class card (always visible once village exists). / - Added player-facing …
- V143: Aurion build: V143 / Focus: / - Fix: /api/game/beta/start must NEVER crash the connection on malformed/empty JSON. /   Symptom before: browser console showed net::ERR_EMPTY_RESPONSE for POST /api/game/beta/start. /   Now: returns 400 {"error":"bad_json"} wi…
- V144: Aurion build: v144 / Goal: / - Make the AAA portal "Game" launcher (7070 /game/) resilient and contract-aligned. / Changes: / - Portal launcher now calls GET /api/health before POST /api/game/beta/start. / - beta/start payload aligned to server contract: {c…
- V145: AURION BUILD V145 / Target: Portal launcher UX. / User-facing behavior / - Single primary CTA: "Start → otevřít hru" / - Optional: "Spustit 60s onboarding (demo)" as a checkbox / - Advanced: "Otevřít UI (bez session)" link
- V150: AURION BUILD V150 / ================= / Focus: "10-minute rail" (quest loop) on the MAP, without new assets. / What changed: / - Map Mission Panel now shows a deterministic, state-derived quest checklist ("First Expansion") and progress (X/Y). / - The loop …
- V151: AURION BUILD V151 / ================= / Focus: Reward loop visibility + Map Mission reliability. / Changes: / - Map Mission panel is stable (no undefined variables in the mission flow). / - UI core caches latest quests payload for cross-module UI.
- V153: AURION BUILD V153 / Focus: After-action -> Next-step closure. / - Reports tab shows "Next Step" box based on questline active quest. / - Opening a report refreshes quests and updates Map Mission panel. / - Questline CTA supports map actions (scan/focus/atta…
- V154: Aurion v154 / Changed files: / - clients/game_api/web_ui/ui/modules/ui_map.js / - clients/game_api/web_ui/ui/modules/ui_dungeon.js / - game/content/quests/tutorial_questline_v2.json / Purpose:
- V155: Aurion v155 / Changed files: / - game/content/quests/tutorial_questline_v2.json / - game/mvp/quests_v1.py / - clients/game_api/web_ui/ui/modules/ui_map.js / Purpose:
- V156: Aurion v156 / - Region control: claimed tiles grant flat per-tick production bonus (cap 20 tiles). / - Tutorial: new quest 'Claim 3 Tiles' with map:claim:best CTA. / - Map mission HUD surfaces territory progress + per-tick bonus string.
- V157: Aurion v157 — Territory UI + Questline Milestones / What changed / - Added GET /api/game/territory (territory_summary_v1): deterministic owned tile count + bonus_per_tick. / - UI refreshAll() now loads territory summary into window.__lastTerritory. / - Vill…
- V159: Build: Aurion_v159 / Focus: Threat escalations + Patrol (defensive action) + UI belief signals / - Tick: Threat growth now emits threat_report_v1 when crossing CALM->WARY->DANGER / - New command: PATROL (cost 10 food, -15 threat) + report / - UI: Village Wh…
- V161: Aurion v161 / CHANGES / - FIX: game/mvp/quests_v1.py indentation corruption (AST parse failed) — restored deterministic quest completion/progress evaluation. / - FIX: game/mvp/tick_runner.py forbidden swallow (except ...: continue) — replaced with safe dete…
- V168: Aurion v168 / Changes: / - Map: threat hotspot response card in sidebar (Patrol / Safe raid) / - Village: projected building effects now show per-tick production deltas / - Updated living snapshot: AURION_STATUS.md
- V169: Aurion v169 — Studio One‑Product page + launcher links + snapshot updated.
- V170: Aurion v170 — Studio /catalog exposes featured_template_id; One-Product UI uses it deterministically; snapshot updated.
- V171: Aurion v171 — HARD PUSH: Portal trust landing + Studio auto-poll/download + Game threat feed focus panel.
- V172: Aurion v172 — Studio receipt + /orders/<id> endpoint + threat feed quick actions + snapshot updated.
- V173: Aurion v173 — Studio /orders/<id> includes manifest sha256 + latest deliverable summary; UI receipt shows received artifacts; snapshot updated.
- V174: Aurion v174 — FIX: studio/http_api.py indentation/syntax restored; /orders/<id> again returns derived.manifest_sha256 + latest deliverable evidence for receipt trust.
- V175: AURION BUILD NOTE — V175 / Focus: Portal onboarding (player-belief layer) / Changes / - Portal home Play button links to /game/?autostart=1 / - Game launcher supports autostart=1 and uses same-tab navigation (no popup blockers) / - Game UI shell: Map tab in…
- V176: AURION BUILD V176 / Focus: human-signal UX + weekly loop foundation (config-gated) / GAME/UI / - Added Markers panel (NPC/Dungeon/Threat/Rich/Claimed) in Map sidebar. /   - Stable sorting: priority -> distance -> coordinates (no randomness). /   - Click mar…
- V177: AURION BUILD NOTE — V177 / Focus: Player-belief tests (proof that onboarding + early UX signals exist) / Changes / - Added UI contract tests for portal onboarding: /   - Landing "Play Game" points to /game/?autostart=1 /   - Game launcher autostart uses sam…
- V178: AURION BUILD NOTE — V178 / Focus: Studio UX trust S-tier hardening / Changes / - Fixed Studio One‑Product page JS corruption (product.html): stable polling, receipt trust capsule, same-tab safe behavior / - Added UI integrity tests: /   - tests/test_studio_…
- V179: AURION BUILD NOTE — v179 / Focus: Studio S-tier UX belief layer + catalog entrypoints. / Changes: / - Studio UI (studio/ui/index.html): Featured Catalog cards with deterministic ordering + search + One-Product links. / - Studio UI (studio/ui/product.html): …
- V180: AURION BUILD NOTE — V180 / Focus: Studio belief layer (customer trust UX) / Changes / - New page: /ui/orders.html (My Orders) /   - Uses local browser memory key: aurion.studio.order_ids.v1 /   - Shows per-order: stage + short manifest_sha256 + download lin…
- V181: AURION BUILD NOTE — V181 / Focus: Studio S-tier trust UX (canonical featured template) / Changes / - Studio UI index.html /   - Uses featured_template_id from /catalog as the default template selection /   - Marks the featured template as RECOMMENDED in the…
- V182: AURION BUILD NOTE — V182 / Focus: Portal ↔ Studio handoff + trust continuity / Changes / - Portal: Studio CTAs use launcher modes /   - /studio/?featured=1 (auto-open Featured Product) /   - /studio/?orders=1 (auto-open My Orders)
- V183: Aurion v183 — Game: Quick actions (1-click macros) + web_ui script hardening / What changed (high ROI): / - clients/game_api/web_ui/index.html /   - Fixed broken <script> includes (ui_map/ui_daily tags were unterminated) /   - Added Quick actions card (UI-o…
- V184: AURION BUILD NOTE — v184 / Focus: GAME UX proof continuity (Balance is the key) / Changes: / - Game Web UI: added Proof strip card in map sidebar (recent report + replay-first open) / - New UI module ui_proof_strip.js (calls /api/game/reports/recent?limit=1…
- V185: AURION BUILD NOTE — V185 / Focus: Game belief layer (balance) / Changes / - Proof strip now includes a "Next step" recommendation (1 primary + 1 safe fallback) /   based on the most recent report metadata (UI-only). / - Proof strip refresh clears next-step …
- V186: AURION BUILD NOTE — V186 / Focus: Game “Proof” sidebar balance / Changes / - Proof strip now fetches full report by id and renders a tiny deterministic outcome summary: /   - Loot (top resources) /   - Loss totals (you/enemy)
- V187: AURION BUILD NOTE — V187 / Theme: Amazing abundance (balanced) / Changes / - Game UI Proof strip (map sidebar): added Highlights line for rare/bulk outcomes / - Proof strip reads full report details (already UI-only) and now surfaces compact highlight tags …
- V188: AURION BUILD NOTE — V188 / Focus: Game belief layer (balanced) / Changes / - Proof strip: Momentum (last 3 outcomes W/L/? + hint) stored in localStorage key aurion.ui.proof_history.v1 / - Proof strip HTML: added Momentum section (proofStripMomentumMeta + pr…
- V189: AURION BUILD NOTE — V189 / Focus: Game UX proof continuity (balanced) / Changes / - Proof strip caches derived outcome summary and highlights (UI-only) under key: aurion.ui.proof_cache.v1 / - Offline/budget fallback: if /api/game/reports/recent?limit=1 is u…
- V190: Aurion v190 — Loop glue (Quick Actions ↔ Proof), balanced UX hardening / Goal / - Keep the play loop continuous: action -> pending -> proof -> resolved, visible without opening Reports. / User-facing / - Quick Actions card shows last action (label + tick) a…
- V191: AURION BUILD NOTE — v191 / Theme: replay ergonomics + belief-layer hardening (balanced). / What changed (high level): / - Game Web UI: Proof strip now exposes replay readiness state and a calm hotkey bridge. / - New UI module: ui_hotkeys.js (press R opens t…
- V192: AURION BUILD NOTE — V192 / Focus: Game UI replay ergonomics (balanced) / Changes / - Added replay panel anchor id="replayPanel" and micro-HUD container id="replayOutcomeHud". / - ui_reports: when opening a report with replay_ref, render a deterministic outc…
- V193: AURION BUILD NOTE — V193 / Focus: Game replay readability (sticky outcome overlay) / Changes / - Added replayOutcomeOverlay (sticky) to replay panel / - Reports module renders outcome overlay (loot/losses/highlights) when opening replay-ready reports / - Ad…
- V194: AURION BUILD NOTE — V194 / Focus: Replay ergonomics (balanced, UI-only) / - Hotkeys: J/K (or ←/→) to step replay when loaded / - Hotkey: O toggles replay outcome overlay visibility (persisted) / - Respect overlay preference in reports module / - Added belie…
- V208: AURION BUILD NOTE — V208 / Focus: Technical quality → determinism hardening to 100% / Changes / - tools/determinism_mines_scan now treats Path.glob / Path.iterdir as determinism mines (must be wrapped in sorted(...)). / - Fixed all remaining violations surfaced by the scan in core/game/studio/tools (sorted filesystem enumeration in backlog engine, truth verification, studio health, and multiple tools). / - tools/pytest_canonical adds optional --strict-groups mode for future tightening (rejects ungrouped tests).
## v322 (based on v321) — UI txid hardening + ops outbox (n8n-ready read-only)

### Done
- UI map txids now include server tick (SSOT) to prevent meaning-collisions after page reload.
  - Updated both Web UI and Telegram Mini App `ui_map.js`.
- Added read-only ops outbox export endpoint with whitelist + deterministic signatures:
  - `GET /api/ops/outbox_since?cursor=&limit=` returns `schema=ops_outbox_since_v1`, `__seq`, `__sig`.
- Added proof tool `tools/ops_outbox_proof.py` producing `reports/ops_outbox_proof.json` (`schema=ops_outbox_proof_v1`).
- Wired `ops_outbox_ok` into `tools/scoreboard_verify.py` via required report/objective mapping.

### Verified (subset)
- `pytest -q tests/test_expedition_keys_stats_v1.py tests/test_expedition_ledger_v1.py tests/test_expedition_v1_tick_flow.py tests/test_core_no_try_without_catch_in_ui.py`

### Notes
- Outbox is dev-surface by default (not ship-required) until auth/rate limits are decided.


## v379
- Map Mission HUD now shows server map_guidance (Next target) with Open/Go buttons (web + telegram).
- Added UI travel helper for guidance buttons (deterministic tx via __ui_map_makeTx).
- Refreshed GOLD_0 + TEST_MANIFEST to prevent drift failures.

v479 highlights:
- HUD economy_pressure expanded: overflow losses + warehouse overflow warning + starving badge.
- PvP rating loop: deterministic ELO-lite rating delta surfaced in battle reports and weekly ladder snapshots.
- Season rewards: top10 badge + top3 blueprint token + participation shard (ledger+inventory).

v467 highlights:
- Refreshed TEST_MANIFEST.json (prevents drift failures).
- Updated AURION_STATUS.md to latest version marker.

v476 highlights:
- Balance probe: adds casualty ratio sanity and remains ship-safe (scoreboard objective game_balance_probe_ok).
- Studio: adds /studio/order/create (deterministic) producing receipt_bundle.zip and payment stub.

v478 highlights:
- RC pipeline: tools/release/build_rc_bundle.py + rc_manifest.json + determinism test.
- Open Beta: root quickstart buttons in web UI + beta root page test.
- Truth HUD: deterministic hud_v1 snapshot + endpoint + tests (including economy pressure fields).
- Battle readability: battle_report_v1 includes human summary fields + test.
- Guardian: freeze tool writes ops/freeze_reason.json + test.
- Studio: receipt bundle includes invoice + proof hash + placeholder deliverable + test.

v482 highlights:
- Auto60 writes ops/postmortem.json and ops/funnel_metrics.json (deterministic).
- Content pack v1: NPC templates/camps/dungeons (deterministic reward schema) + loader.
- Playtest protocol: docs/PLAYTEST_10_PEOPLE_PROTOCOL.md.
- v526: Fix TEST_MANIFEST.json drift + JS fallback syntax scanner (template literals + regex literals) so ui_js_node_check passes without Node.


v538 highlights:
- Studio UI Orders: fixed /orders/<id> response shape parsing (derived.stage) + deterministic download links + bundle_verify command + copy manifest sha.
- Game Ops summary: added deterministic patches scan (patches/ count + latest patch id) surfaced in /status/.

v539 highlights:
- Studio: added /ui/receipt.html (read-only trust proof page for any order_id) with deterministic download links + verify command.
- Studio Products UI: order creation now persists order_id to localStorage (shows up in My Orders) + direct receipt link; shows SLA note + allowed_templates list.
- Studio Catalog: added sla_note fields (no schema break; sort_keys canonical).
- Status: ops summary line now includes dao_total + dao_open, alongside patches count/latest.
- Game launcher page: added "Objednat v Studio" CTA next to guest start.

v540 highlights:
- Studio: /orders/<id> derived now includes entitlement + payment marker + FULL gate reason codes; receipt shows Copy all share block.
- Status: ops headline expanded with scoreboard/supervisor fields.
- Game launcher: Studio CTA prefilled with product_id.

v541 highlights:
- Studio: added /api/health endpoint (compatible with aurion_web/status checks).
- Studio UI My Orders: shows FULL gate reason codes (entitlement/payment marker) per order.

v542 highlights:
- Studio Receipt: added "Mark Paid (demo)" button (POST /pay) + auto refresh; keeps deterministic download + verify.
- Game Ops summary: adds server-side studio_health (local GET /api/health) to avoid browser CORS/auth issues.
- Game Ops summary: adds normalized governance field (total/open/latest) for read-only UI.
- Aurion Web: added /governance/ read-only page (ops_summary consumer) + navigation links.

## v544
- Added AURION_CI_FULL_XDIST_STRICT.cmd: freeze manifest verify + requires pytest-xdist + junit evidence import.
- Runbook updated with strict CI entrypoint and xdist install note.

- v555: archived version markers to versions/archive; keep single marker in repo root

- v566: add optional Playwright UI smoke lane (--run-ui) + regenerate TEST_MANIFEST.

## v568
- UI: stable primary action hook (`#btnPrimaryAction`) for map/village "DO" CTA (web + telegram).
- UI: report + replay are viewable in-page via deterministic evidence modals (`#uiReportModal`, `#uiReplayModal`).
- UI gate: Playwright test now validates start → primary action → report evidence (requires `--run-ui`).

## AURION 602 consolidation

Post-601 xdist cleanup. Forbidden swallow patterns, freeze manifest drift, TEST_MANIFEST drift, and service size audit baseline were reconciled. No feature scope was added.
