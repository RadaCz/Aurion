# CONTRACT AUDIT 2026-07-16 (iteration 1)

Auditor: Claude playtester (Playwright / tools.ui_evidence_v1, click-only evidence).
Stack: REAL launcher at http://127.0.0.1:8080 (cache-bust b1784208111759), fresh world via /play.html?fresh=1, player guest_00003 (Sylvan), ~90 min real-time play, tick 141 -> 1223 (~1 tick / 3.3 s; dev/tick returns 403 dev_only on this stack, so ALL waits were real).
Evidence: screenshots in reports/ui_review/playtest_20260716/ (referenced per finding). API used only for the dev-tick attempt + read-only status orientation; every verdict below comes from clicking the UI.

## (a) Contract table - articles 1-10 x A/B/C/D

A = reachable by click from navigation. B = functional end-to-end by clicking. C = understandable (UI says what it's for). D = honest (states/prices/errors).

| # | Article | A | B | C | D | One-line verdict |
|---|---------|---|---|---|---|------------------|
| 1 | ENTRY | PASS | PASS | PASS | FAIL | Name+faction+doctrine flow shows on ?fresh=1, village in 8.8 s - but the chosen name is discarded (shows "Velitel" + guest_00003) |
| 2 | VILLAGE | PASS | PASS | PASS | FAIL | Build/upgrade work via inspector; queue+ETA visible; but inspector shows NO cost/time, warehouse promises +250 delivers +200, build click has no ack |
| 3 | MAP | PASS | FAIL | PASS | PASS | Tile click NEVER opens the panel for a real mouse (pointer-capture bug); pan works; selection lost on refresh; panel content (opened synthetically) is excellent |
| 4 | ARMY | PASS | PASS | PASS | FAIL | Costs/times per unit shown, train ack under 200 ms; but rapid clicks are silently dropped (4x "Train +5" = 1 batch) and commander state lags minutes behind the server |
| 5 | SCOUT-RAID | PASS | FAIL | PASS | FAIL | Scout, report and intel work; raid is un-launchable when outmatched (no player-decides), "Raid again" CTA flickers out of the DOM, attack modal opens after 6.5 s with zero pending state; battle never reached in ~90 min |
| 6 | EXPEDITION | PASS | PASS | PASS | FAIL | Full chain send/arrive/start/choices/key+XP works, but every step advances only on the next tick with no ack, the hall intermittently lies ("L0 - not awakened" while hero is L1 awakened mid-run), "Claim rewards" vanishes before it can be clicked, raw id tutorial_keyrun + "? ticks" shown |
| 7 | DUNGEON | FAIL | FAIL | PASS | FAIL | Key + ~9 militia consumed on "Enter dungeon", then NOTHING: no result, no report, no gear, no returning march after 60+ ticks; also only reachable through the broken map click |
| 8 | RESEARCH | FAIL | FAIL | PASS | FAIL | Nav item is display:none (progression-gated on first combat, which is itself broken); the tree is good, "Start research" returns 200/queued but the tree never shows progress or completion |
| 9 | MARKET | FAIL | FAIL | FAIL | FAIL | Nav item display:none, JS-click does nothing; "Build Marketplace" inspector click silently dropped (no queue entry, never built); no UI explains how to unlock Market |
| 10 | SEASON | FAIL | FAIL | FAIL | FAIL | Kingdom nav display:none and dead even when force-clicked; season strip hidden; no leaderboard/objectives/verdict anywhere - while onboarding step 6 explicitly tells the player to "Open Kingdom" |

Universal-standard status: violations of (1) dead CTA, (2) immediate ack, (3) silent fail, (4) no lies / no raw IDs, (5) valid next action, (6) CS completeness + stability across viewports were each observed - details below. (7) built-dominates: PASS at 1920x1080, acceptable at 1280 (empty slots read slightly heavy but marked "+").

## (b) Findings, sorted by severity

### blocks-loop

1. [Art. 3, 5, 7] Map tile click is dead for a real mouse - the entire "tile click ALWAYS opens panel" promise fails.
   Violates: "tile click ALWAYS opens panel with context actions" + universal (1).
   Observed: physical clicks on 4 different plain tiles + POI + enemy tiles select nothing (S.sel stays null, selection FSM stays IDLE, no sheet). Synthetic el.click() opens the correct rich panel. Event-capture log proves the cause: map_interact.js calls gridWrap.setPointerCapture() on pointerdown, so pointerup/mouseup/click retarget to .map-grid-wrap - click never reaches the tile (pointerdown hits DIV.tile#map-tile-4-0, mouseup/click hit DIV.map-grid-wrap). Pan/zoom still work.
   Repro: Map tab, left-click any tile at 1280x800. Nothing happens.
   Evidence: a3e_clicks run log (4/4 dead), a3f_theory event log, a3c_js_click_desktop.png (panel via synthetic click), a3_map_initial_desktop.png.

2. [Art. 7] Dungeon run consumes the key AND the squad and produces nothing.
   Violates: "key, dungeon run, gear drop" + universal (2)(3); exactly-once economy visible to the player.
   Observed: "Enter dungeon" (Tier 1 at (10,-6), 13 militia, 1 key) POSTed /api/game/command 200 queued; militia dropped 13 to 4, server dungeon_keys 1 to 0; after 60+ ticks (~6 min real): travels empty, no DUNGEON_RESULT in feed, Reports Dungeon filter says "No reports match this filter", hero inventory empty, no gear, no return. Squad + key gone silently.
   Repro: map, select dungeon POI, Raid CTA, pick tactic, Enter dungeon, wait.
   Evidence: a7_dungeon_modal_desktop.png, a7c/a7d run logs, server status read (dungeon_keys=0, troops militia:4).

3. [Art. 5] The scout-raid core loop cannot be completed by clicking.
   Violates: "scouted NPC: Raid (primary)", "player always knows what to do next", "blind attack (with warning)" (player-decides).
   Three independent breaks:
   a) When outmatched (3 vs 17), the attack modal offers NO launch button at all - the confirm becomes "Train militia" (a5l_attack_modal_desktop.png). The contract "attack with warning" is replaced by a hard block.
   b) The raid gate (~27 militia) directly contradicts the scout report next-action "Train 2 more militia" - following the game advice leaves you unable to raid.
   c) "Raid again" in the scout report is unstable: it opened the modal once, did nothing on a later identical click (0 POSTs, no modal, no error, 145 s wait), and twice was absent or vanished from the DOM mid-wait (the report card flaps on re-render).
   Additional: clicking the map-sheet Raid CTA gives no pending state and the modal appears only after ~6.5 s - a player reads it as dead.
   Evidence: a5c_scout_report_detail_desktop.png, a5g/a5h/a5j/a5l run logs.

4. [Universal 2/3; hits Art. 2, 4, 8, 9] Clicks are silently dropped across the whole UI - no ack, no error, no queue entry.
   Violates: "every action confirms immediately", "every failure says WHY and WHAT NEXT".
   Observed instances: (i) 4x "Train +5" clicks produced exactly 1 POST and 1 trained batch, the rest vanished; (ii) "Build Marketplace" inspector CTA: no POST, no queue entry, never built (the workshop ordered the same way in the same run WAS built); (iii) taskmaster build CTA click right after a "Claim reward" click: no POST, no change for 33 s; (iv) "Start research": 200 queued but the tree shows "Available / Start research" forever (no in-progress state, no completion after 8+ ticks); (v) expedition choice buttons take effect only on the next tick and give no feedback, so players re-click into the void.
   Evidence: a6_expedition POST log (1 of 4), a8d/a9_market logs, a2b ack samples (12 samples over 1.8 s, zero change).

5. [Art. 8, 9, 10] Research, Market and Kingdom/Season are unreachable: display:none in the More menu - while onboarding step 6 sends the player to Kingdom.
   Violates: "REACHABLE by click from navigation", "nothing lies", "player always knows what to do next".
   Observed: #navMarketBtn, nav-research-btn, nav-kingdom-btn all display:none (server vertical_slice.ui_hide; research unhides after first combat - unreachable because of finding 3). Force-clicking Market/Kingdom does nothing. No UI explains that these exist or how to unlock them; tour step 6 says "Open Kingdom - alliance, season, dungeons, and more live in one hub" and highlights a hidden button. No season goals, leaderboard or verdict visible anywhere.
   Evidence: a8b_menu visibility dump, a8b_more_menu_open_desktop.png, tour card 6 text in a0_tour log.

6. [Stability] Boot intermittently hangs forever on "Founding village..." and the API intermittently returns 502.
   Violates: universal (2)(3)(6) - works fresh and aged.
   Observed: two independent page loads (mobile, then 1920x1080) stuck over 35 s on the boot spinner with 0 failed requests, no error, no retry offered; a fresh browser context booted the same session instantly. Separately, 8x "502 Bad Gateway" console errors across two runs (~tick 1000-1060).
   Evidence: a11_mobile_village_mobile.png, a11_hd_village_desktop_hd.png (both stuck spinner), a12_boot log, a7b console errors.

### confusing

7. [Art. 1] The entered commander name is thrown away. Entry asks for a name ("Auditor" typed), but the session stores display_name:null; the HUD shows generic "Velitel"/"Commander" and the village header shows the raw id. Cause visible client-side: api.js startFreshSession builds S.sess without ever reading a name field from the response. Violates "name + faction, own village" + universal (4). Evidence: a1_* screenshots, S.sess dump.

8. [Art. 2, 5; universal 5] The taskmaster lies about the next action and its Claim reward is dead. At tick 1223 the taskmaster still says "Scout (5,0)" (done at tick 481) and Focus still says: Claim reward for "Build Crop Field Level 1" (built ~800 ticks earlier). Clicking "Claim reward" produced no toast and no change, and the link re-appeared later with a different reward (+50 Food changed to +80 Food +80 Iron) for the same task title. Evidence: a13_hd_village_desktop_hd.png, a2b log.

9. [Art. 6] Expedition surfaces lie between ticks. The hall showed "Commander L0 - not awakened / Awaken your commander first" while the server said awakened L1 mid-run at step s3_end; "Claim rewards" auto-vanished ~10 s before it could be clicked (the reward WAS granted); progress shows "Commander marching - ? ticks" (a literal question mark). Evidence: a6f_stuck log, a6d/a6f screenshots.

10. [Art. 5] A stored scout report mutates. The same (5|0) report card read "Fortified camp - Has medium defense" and later "Strong NPC garrison - Has heavy garrison" - the card re-renders from live deck data instead of the stored report. A report must be a record. Evidence: a5c vs a5f logs.

11. [Art. 2] The build inspector shows no cost and no build time. The empty-slot inspector (Warehouse) shows only description + impact + CTA; cost and time exist only in the taskmaster card and the hover tooltip. Contract: "click empty slot = build (cost, time)". Evidence: a2_empty_slot_inspector_desktop.png.

12. [Art. 3] Map selection does not survive refresh. After selecting a tile and reloading, the tab resets to village and S.sel is null. Evidence: a3_map log ("after refresh: tab village, sel null").

### cosmetic

13. [Universal 4] Raw internal IDs in player copy: "guest_00003 - Sylvan" (village header + HUD), "occupied by npc_village_0" (scout feed), "Quest reward claimed: t2_found_village." (reports), "tutorial_keyrun" (expedition modal header). Evidence: a1_village_after_entry_desktop.png, a5f/a6e logs.

14. [Universal 4] The warehouse promises "storage +250" but caps move 1500 to 1700 (+200). Evidence: a2b resbar dump.

15. [Universal 6] 1280x800 layout: the 4th resource card wraps to a second row and covers the village identity bar / taskmaster header (the food card overlaps "guest_00003 - Sylvan - Greenbuilders"; "CURRENT TASK" overlaps strikethrough text behind it). Fine at 1920x1080. Mobile 390x844: the top resource row is clipped at the viewport top and the 4th card is clipped on the right; no horizontal overflow. Evidence: a5_rail_desktop.png, a3b_tile00_clicked_desktop.png, a12_mobile_village2_mobile.png.

16. [Universal 6, CS] EN leaks in the CS locale: Focus strip shows: Cil: Claim reward for "Build Crop Field Level 1" (quest titles + claim label untranslated); tip "...postav Barracks pro archery a scouty" mixes EN unit/building names while the same screen says "Kasarna"; reports keep filter labels "Quest"/"Dungeon". The entry flow, village buildings, map and reports are otherwise fully Czech and read well. Evidence: a11_cs_village_desktop.png, a1_village_after_entry dump, a11_cs_reports dump.

17. [Art. 7] The dungeon tactic detail renders empty stat rows - "approach: / clash: / morale:" with no values. Evidence: a7_dungeon_modal_desktop.png.

18. [Art. 1] Tour step 2 claims "Crop Field queued - watch the build timer" even when nothing was queued (advancing via "Got it" without building). Evidence: a0_tour log.

19. [Art. 3] A scouted-tile sheet shows "Out of current range" while simultaneously offering an enabled Raid CTA (dungeon tile (10,-6)); it is ambiguous which action the range note applies to. Evidence: a7_dungeon_sheet_desktop.png.

## What worked well (for fairness)
- Entry flow (identity, faction, doctrine, founding) is complete in CS and EN, 8.8 s to a real village, skippable.
- The Army tab is the best surface: per-unit cost/time, roles, locked-unit explanations, sub-200 ms training ack.
- Attack-modal honesty (enemy count, expected losses, "the gate opens around 27") and the map sheet intel/actions (when opened) are excellent.
- The expedition hall list (risk/travel/reward per pick) and research tree copy (concrete effects per node) are clear.
- Zero JS console errors across ~25 sessions (apart from the 502 bursts).

## Method note / blockages
- POST /api/game/dev/tick returns 403 dev_only on the launcher stack (no AURION_DEV_MODE); all waits were real-time.
- Because map clicking is broken (finding 1), tile selection for articles 5/7 was done via synthetic selectTile() - this is itself the evidence for finding 1, and every button inside the opened sheet was then clicked for real.
- Battle + replay (art. 5 "battle replayable") could not be reached - blocked by findings 2 and 3; unverified rather than absent.

## CONTRACT AUDIT 2026-07-16 (iteration 2 — INLINE spot-check)

> Poznámka k metodě: nezávislý playtester subagent 4× spadl na API 529 (server-side overload) dřív, než zpracoval jediný token. Tato iterace je proto INLINE spot-check makera nad :8080 (restart stacku, cache-bust ověřen) + klik-důkazy pořízené během slice verifikací. **Plný nezávislý playtester re-walk zůstává DLUŽEN před akceptací** (akceptace vyžaduje playtester 2× po sobě čistě, EN i CS — maker nikdy nesoudí sám sebe finálně).

### Verdikty re-testů oprav (klik-důkazy na :8080)

| Fix | Verdikt | Důkaz |
|---|---|---|
| CONTRACT-1 mapa fyzický klik (čl. 3) | CONFIRMED FIXED | art3_verify 9/9: page.mouse klik → panel+CTA; drag panuje bez výběru; reselect; přežije renderMap; zavření drží |
| CONTRACT-2 dungeon sink (čl. 7) | CONFIRMED FIXED | art7_verify 7/7: vstup → raid modal (0 quick/dungeon_enter POSTů) → confirm → DUNGEON_RESULT ve feedu → dungeon report v /recent → bez console errors |
| CONTRACT-3 outmatched raid (čl. 5) | CONFIRMED FIXED | art5_verify: pending shell <800 ms při 2.5 s latenci; confirm „Launch raid anyway" (mission-action=raid); sekundární „Train army first"; klik POSTuje quick/raid |
| CONTRACT-4 tiché kliky (std 2) | CONFIRMED FIXED | iter2_spotcheck: spolknutý rychlý Train klik zobrazil busy toast („Ještě zpracovávám tvůj poslední rozkaz — okamžik…" — česky, protože stack běží v CS defaultu dle navigator.language) |

### CS spot-check

- Tab labely česky (Vesnice/Mapa/Armáda/Reporty), žádné raw i18n klíče v body, `common.busyWait` přeložen. PASS.

### Potvrzené stojící nálezy (fronta)

1. **Skrytá navigace** (čl. 8/9/10): market=hidden, research=hidden, kingdom=hidden (computed display:none) — onboarding krok 6 přitom posílá hráče do Kingdom. → CONTRACT-5.
2. **Boot/stack degradace** (čl. 1 + nález 6): :8080 stack po ~2 h provozu s více guesty přestal odpovídat na beta/start (timeout 30 s; reprodukováno dnes ve 21:0x, vyřešeno restartem launcheru). → CONTRACT-6 spolu se zahazovaným jménem při vstupu.
3. Zbývající z iterace 1 (neřešeno tímto checkpointem): inspektor bez ceny/času + warehouse +250/+200 (čl. 2 D), commander state lag (čl. 4 D), expedice kroky bez acku + síň lže o L0 + „Claim rewards" mizí + raw id tutorial_keyrun (čl. 6 D), research strom neukazuje progress (čl. 8 B), „Raid again" CTA stabilita (čl. 5, částečně adresováno busyGate — ověří plný re-walk).

### Regresní pojistka

Dev lane po všech 4 slicech: 1128→1127 passed, 0 failed (poslední běh 1127 + manifest regen). Map cluster + art5/7 contract testy zelené. Žádná regrese zaznamenána.

## CONTRACT AUDIT 2026-07-16 (iteration 2 — full re-walk)

Auditor: independent playtester subagent (Playwright / tools.ui_evidence_v1, physical clicks; page.mouse for map/village, trusted element clicks elsewhere).
Stack: REAL launcher at http://127.0.0.1:8080. First half on the aged world (guest_00008, tick ~1000); mid-audit the stack degraded (status 4 s/call, page boot 13 s -> 19 s -> 45 s+ -> 90 s+ timeout) and was restarted per protocol — second half on a FRESH world (guest_00004 "Auditor Two", tick 25 -> ~1200, ~3 h of real-tick play; EN re-entry as guest "EnAuditor"). dev/tick is 403 — all waits real (3 s tick).
Evidence: reports/ui_review/playtest_20260716_iter2/*.png (referenced inline). UI language: CS by default (headless Chromium inherits OS locale), explicit ?lang=cs and ?lang=en passes done.

### (a) Contract table — articles 1-10 x A/B/C/D

| # | Article | A | B | C | D | One-line verdict |
|---|---------|---|---|---|---|------------------|
| 1 | ENTRY | PASS | PASS | PASS | FAIL | Name+faction+doctrine in 2.8 s on fresh stack; #meV shows the chosen name (fix works) — but identity strip still shows raw "guest_00004 · Lidé", and on an aged stack boot degrades 13->90+ s behind a lying "Zakládám vesnici…" spinner |
| 2 | VILLAGE | PASS | PASS | PASS | FAIL | Every slot (9/9 incl. fields+lab) now shows cost+time in the inspector; builds work; but warehouse still promises +250 and delivers +200, HQ upgrade shows no cost row, and a completed build can render as unbuilt in-scene for 8+ ticks |
| 3 | MAP | PASS | PASS | PASS | FAIL | Physical tile click opens the sheet 3/3, drag pans without deselecting, close holds — but selection does NOT survive page refresh (tab->village, sel null), map takes ~8.6 s to populate, and a scouted camp fell back to "Scout" primary while intel was stale |
| 4 | ARMY | PASS | PASS | PASS | FAIL | Per-unit cost/time, 13 ms train ack, busy toast on rapid clicks (fix works); but launched missions are invisible — marches dock empty + "Nic neběží" while your whole army is out |
| 5 | SCOUT-RAID | PASS | PASS | PASS | FAIL | FULL chain completed by clicking for the first time: scout -> report+intel -> raid -> battle -> defeat/victory reports -> working turn-by-turn replay; but zero launch ack, no march shown, advice contradicts the gate (report "train 3" vs modal "recommended 9"), report bodies half-EN |
| 6 | EXPEDITION | PASS | PASS | PASS | FAIL | send -> arrive -> start -> 4 choices -> key+XP all clickable; but every step lags 1-2 ticks with a stale scene, the claim state flaps away in <2 ticks, raw id "tutorial_keyrun" in the modal header, scenes/choices 100% EN in CS, the arrival banner CTA is buried UNDER the resbar, and a finished expedition leaves NO report in Reports |
| 7 | DUNGEON | PASS | PASS | PASS | FAIL | Entry opens the dungeon-raid modal in 0.05 s (no silent POST), key burns exactly once, DUNGEON_RESULT lands in feed + Reports (fix works) — but the report headline says "Kobka pročištěna" with a green check while the body says the raid was REPELLED with 4 militia lost, and tactic stat rows are still empty |
| 8 | RESEARCH | FAIL | FAIL | n/a | FAIL | vertical_slice.ui_hide.research=true on the launcher world — nav hidden, even openResearchPanel() renders nothing; CONTRACT-5b unverifiable by clicking |
| 9 | MARKET | PARTIAL | FAIL | PASS | FAIL | Nav hidden, but marketplace IS buildable via the slot inspector and the market modal opens from the built slot — then BOTH trade CTAs POST /api/game/market/accept_offer which returns 404 not_found, swallowed silently; no trade is possible |
| 10 | SEASON | FAIL | FAIL | FAIL | FAIL | Kingdom nav hidden; season S1 ended and rolled to S2 mid-audit with NO verdict anywhere; #seasonHudPill renders visible but EMPTY; API has "Season S2 · 931 ticks left · Rank #1" that no surface shows |

### (b) Verdict per fix (re-tested with physical clicks)

| Fix | Verdict | Evidence |
|---|---|---|
| CONTRACT-1 map click (art. 3) | PARTIAL | 3/3 page.mouse tile clicks open the bottom sheet with context CTAs (c1_tile_selected); drag pans without changing selection; close holds across ticks (open -> closed -> still closed 4.5 s later). BUT selection does not survive a page refresh: after reload tab=village, S.sel=null, FSM IDLE (c4_after_refresh) — the contract sentence "výběr přežije refresh" is still broken |
| CONTRACT-2 dungeon sink (art. 7) | CONFIRMED FIXED | Map POI (3,-5) sheet primary -> dungeon-raid-modal in 0.05 s with tactics/cancel/confirm, zero POSTs before confirm (g3_dungeon_modal); confirm -> 1 POST, key 1->0, DUNGEON_RESULT in player_feed 2 ticks later, dungeon report under the Reports Dungeon filter (g6_dungeon_reports). New sub-finding: headline/body contradiction (below) |
| CONTRACT-3 outmatched raid (art. 5) | CONFIRMED FIXED | Pending shell 0.02 s after CTA click: "Spustit nájezd — připravuji plán útoku…" (e7b_attack_modal_full); modal shows outmatched banner "Přesilují tě… brána se otevírá kolem 9" with 3v6 (e6_attack_modal); confirm still launches (quick/raid POST), battle resolves, defeat report + replay. Note: the literal "Launch raid anyway" label was not captured on screenshot (modal content fills async) — behavior (launch while outmatched) is proven, the label wording is not |
| CONTRACT-4 swallowed clicks (std. 2) | CONFIRMED FIXED | Train x3 rapid burst: 0 silent drops — every gated click showed "Ještě zpracovávám tvůj poslední rozkaz — okamžik…" (d4_rapid_toast); same toast on expedition-choice re-clicks. First train click acks in 13 ms (button disabled + pending order) |
| CONTRACT-5a tour step 6 Kingdom (std. 5) | PARTIAL — still not doable with a real mouse | At step 6 the kingdom button flips to display:flex (fix ran) — but it sits inside the CLOSED More dropdown (w=0), the spotlight falls back to #primaryScene, and the tour backdrop intercepts the physical click on the More button (elementFromPoint = onboardBackdrop; menu never opens — a4_step6_state). The guard test passes only because it clicks via JS eval, which bypasses pointer interception. A real player still cannot "Open Kingdom" at step 6 |
| CONTRACT-5b research in-progress (art. 8) | UNVERIFIABLE BY CLICKING | vertical_slice.ui_hide.research=true on the launcher stack: navResearchBtn display:none, and even a synthetic openResearchPanel() renders no panel. The fix cannot be exercised on the product path this audit covers; art. 8 stays failed at A |
| CONTRACT-6a entry name (art. 1) | CONFIRMED FIXED | ?fresh=1 entry with "Auditor Two" -> #meV pill shows "Auditor Two" (session stores display_name), survives reload; EN run with "EnAuditor" identical. Residual: village identity strip still shows raw "guest_00004 · Lidé" (a1_village_after_entry, k1_cs_village) |
| CONTRACT-7 inspector cost+time (art. 2) | CONFIRMED FIXED for empty slots; gap on upgrades | 9/9 physically clicked slots (warehouse, granary, market, barracks, wall, lab/Kovárna, 3 field slots) show name + Cena (4 resources with affordability ticks) + Čas (~5 ticků) + enabled CTA (b6_insp_*). Gap: the built-slot upgrade inspector (HQ Lv1->Lv2) shows time (~7 ticků) but NO cost row |

### (c) Regressions

None found in the strict sense (nothing that PASSED in iteration 1 now fails). The boot/stack degradation (iter-1 finding 6) reproduced harder than before: after ~2 h uptime, /api/game/status latency reached 4 s/call and page boots went 13 s -> 19 s -> 45 s+ -> 90 s+ (timeout) until a launcher restart; on the fresh stack the same boots take 2-4 s.

### (d) Remaining findings by severity

#### blocks-loop
1. [Art. 9] Market trading is impossible: both "Přijmout" and "Vystavit doporučený obchod" POST /api/game/market/accept_offer, which returns 404 not_found — and the UI swallows it (no toast, offer card stays, only a console 404). Two accepts produced zero resource exchange (deltas = pure production). Repro: build marketplace -> click slot -> Otevřít Tržiště -> Přijmout. Evidence: j11_market_modal, j14 response log ("Action rejected: not_found").
2. [Art. 9/10, progression] Act 1 never ends, so market/alliance/season stay suppressed forever: after WINNING a raid (content_arc.stats.raids_won flashed 1 at tick 1030), stats reverted to raids_won:0 / first_combat_done:false by tick 1057 and the Act stayed 1. The only unlock path the code promises (first combat) does not fire even on victory — Kingdom/Season/Market nav can never be earned by playing. Evidence: phase-i logs, status probes at ticks 1030/1057.
3. [Art. 8] Research is unreachable: vertical_slice.ui_hide.research=true on the shipped launcher world; nav hidden; synthetic open renders nothing. (Same class as iter-1 finding 5; still true after the fix slices.)
4. [Std. 5, art. 10] Tour step 6 "Otevři Království" is still not doable with a real mouse (see CONTRACT-5a verdict): the backdrop eats the More-menu click and nothing clickable is highlighted. The promised next action is impossible.
5. [Stability] Aged-stack degradation: after ~2 h of uptime the stack serves /api/health in 7 ms but /api/game/status in 4 s; sequential boot calls (me -> status -> ui/home -> defense -> map) push page boot beyond 90 s with only the (false) "Zakládám vesnici…" spinner. Launcher restart fixed it. Evidence: phase_b8b boot log, curl timings.

#### confusing
6. [Art. 5, std. 2] A launched raid is invisible: confirm closes the modal with no toast; marches dock stays empty and Active Orders says "Nic neběží. Začni: Stavět/Cvičit/Průzkum" for the WHOLE outbound+battle+return while the entire army is away (troops home 0). Same for scout missions and the dungeon squad. Evidence: e8/e9 logs.
7. [Art. 6] Expedition step lag + claim flap (iter-1 finding 9 stands): choice clicks POST but the scene stays stale for 1-2 ticks (re-click = busy toast); the hall "claim" state existed <2 ticks before flapping back to "ready" — rewards (key, XP) were auto-applied without the player ever clicking a claim. No expedition report appears in Reports afterwards. Evidence: f8 loop log (keys 0->1 at t=752, hall claim->ready), f6 screenshots.
8. [Art. 7] The dungeon report lies: headline "Kobka pročištěna" + green check while the body says "Dungeon raid repelled (room 1). Losses: 4 militia" — a defeat presented as success. Evidence: g6_dungeon_reports.
9. [Art. 1/5] An auto-replay modal opens UNINVITED ~2 s after every page load (fresh browser context) since the first battle — full-screen, pointer-events:auto, blocks every interaction until "Zavřít" is clicked. It hijacked two later map/village sessions mid-audit. Evidence: j7 overlay probe (rect 0,0,1280,800), phase_c3 interception log.
10. [Std. 2/3] Quest claim gives nothing visible: the persistent "Bitva vyřešena — Vyzvednout odměnu" notification button POSTs /api/game/quests/claim, resources delta 0 after 1.5 s+, no toast, button stays. (Iter-1 finding 8 family stands.) Evidence: l1_after_claim, L1 log.
11. [Art. 6] Expedition arrival banner CTA is rendered UNDER the resource bar at 1280x800: #expeditionArrivalBanner sits at y=8-39 behind the res cards (elementFromPoint = res-need), so its "Spustit expedici" button is unclickable where shown. Evidence: f5_floating_start probe.
12. [Art. 3] Stale-intel fallback is invisible: a camp scouted 100+ ticks ago silently reverts to "Scout" primary with no hint that intel expired; after re-scouting, the same sheet correctly shows "Nájezd s 10 militií" + defenders + last-scout tick. Evidence: i1 vs i19 sheet dumps.
13. [Art. 5] Advice still contradicts the gate: scout report next-action says "Natrénuj 3 milici" (3+3=6) while the attack modal says the gate opens "kolem 9" and recommends 9. (Iter-1 finding 3b stands, numbers updated.) Evidence: e5 report dump + e6 modal.
14. [Art. 2] In-session scene staleness: after the market build completed server-side (buildings.market=1), the village slot still rendered "+ Tržiště" 8+ ticks later in the same session; correct after reload. Build clicks also produce no queue-dock entry within 4 s (CTA disable is the only ack). Evidence: j8 vs j10 logs, b7 sampling.
15. [Art. 3] Map tab takes ~8.6 s to show tiles on a warm session (sequential me/status/ui-home/defense/map calls); honest labeled skeleton, but far beyond the 1-tick standard. Evidence: c2_maploader log.
16. [Art. 5] Scout CTA enabled with 0 scouts: POST fires, server 400s (console error), toast says "nemáš průzkumníky" but no "co dál" and the button stays enabled. Evidence: e4 log.

#### cosmetic
17. [Std. 4] Raw ids/dev copy in player surfaces: "guest_00004 · Lidé" (village identity strip + mobile header), "tutorial_keyrun" (expedition modal header, every scene), awaken toast "…případně posuň tick" (dev tick language). Evidence: k1_cs_village, f6 modal dumps.
18. [Std. 6, CS] EN leaks in CS locale: expedition scenes+choices fully EN ("A merchant points you…", "Force the stone door"); battle report bodies EN ("defenders held at Ironfang Marauders", "Losses: 3 militia", "Dungeon raid repelled… See Reports."); market offers "30 clay -> 50 wood"; map footers "unknown"/"medium"; identity strip "Cíl: Build Crop Field Level 1"; offer titles "Tutorial: The First Key". Czech pluralization "1 ticků"/"3 milici". Evidence: k1/k2 leak scans, f6/e5/g6 dumps.
19. [Std. 4] Warehouse promises "+250", caps move 1500 -> 1700 (+200). (Iter-1 finding 14 stands, re-measured.) Evidence: b6_insp_warehouse (promise) vs b8b resbar (1700).
20. [Art. 7] Dungeon tactic detail still renders empty stat rows "approach: / clash: / morale:". (Iter-1 finding 17 stands.) Evidence: g3_dungeon_modal.
21. [Art. 3] "Mimo aktuální dosah" (out of range) shown while the same sheet offers an enabled raid CTA. (Iter-1 finding 19 stands.) Evidence: g2_dungeon_sheet.
22. [Art. 5] Doubled emoji in the scout CTA label: "🔭 🔭 Průzkum (0,0)". Evidence: e3 sheet dump.
23. [Std. 6] Mobile 390x844: top resource row clipped at the viewport top edge, 4th card clipped right; no horizontal overflow. (Iter-1 finding 15 mobile part stands.) Desktop 1920x1080 renders clean. Evidence: k3_mobile_village, k4_hd_village.
24. [Art. 10] #seasonHudPill is display:flex but contains empty text — a visible empty pill in the HUD while the API carries "Season S2 · 931 ticks left · Rank #1". Evidence: j3 season surface dump.

### What improved since iteration 1 (for fairness)
- The core combat loop is now completable end-to-end by clicking: scout -> report -> raid -> battle -> reports -> turn-by-turn replay (with pause/step). This was fully blocked in iteration 1.
- The dungeon silent sink is closed and key economics are exactly-once (key burns once, result lands in feed+reports).
- Map interaction (click/pan/sheet/close) feels correct; the tile sheet content (terrain, distance, per-resource yields, defenders after scouting, farm-list toggle) is genuinely good.
- The busy toast killed the "click into the void" class of bugs everywhere it was tested.
- Defense against NPC raids produced honest reports both ways (defense held / defense broken with looted amounts), with replays.
- Entry (CS+EN) is fast and clean on a fresh stack, and the chosen name finally sticks in the HUD.

### Method notes / blockages
- The tour backdrop blocks all physical clicks outside spotlighted elements; early village probes were re-run after clicking Skip (which works).
- The mid-audit stack restart (sanctioned by the brief) reset the world; articles 2-10 were walked on the fresh world, entry evidence exists for both worlds.
- CONTRACT-5b could not be exercised (research hidden by config); noted UNVERIFIABLE rather than fixed/broken.
- The literal "Launch raid anyway" label of CONTRACT-3 was not captured (async modal fill); the outmatched-launch behavior itself is click-proven.
- Iter-1 finding 10 (stored scout report mutates) was not re-tested this iteration; it remains open/unverified.

## CONTRACT AUDIT 2026-07-17 (iteration 3 — full re-walk)

Auditor: independent playtester subagent (Playwright / tools.ui_evidence_v1, physical mouse clicks only for verdicts).
Stack: REAL launcher at http://127.0.0.1:8080. Three worlds consumed: world A (guest_00006, killed by stack degradation at ~15 min), world B (guest_00004, killed by degradation at ~60 min), world C (guest_00003 "AuditorTri", where the full combat chain and CONTRACT-8/9 verdicts were earned). dev/tick is 403 — all waits real (3 s tick). Locale: CS throughout (OS default). Evidence: reports/ui_review/playtest_20260717_iter3/*.png + run logs quoted inline.

**Method note / honesty:** the stack degraded 3x during the audit (see finding S1) and an AURION.cmd play restart WIPES the world (finding S2), so articles 6 (expedition) and 7 (dungeon) could not be physically walked this iteration and are marked UNVERIFIED, and the EN-locale and mobile-390x844 passes were not completed. This is a partial re-walk of 8/10 articles; the un-walked parts are labeled, not guessed.

### (a) Contract table — articles 1-10 x A/B/C/D

| # | Article | A | B | C | D | One-line verdict |
|---|---------|---|---|---|---|------------------|
| 1 | ENTRY | PASS | PASS | PASS | FAIL | Name+faction+doctrine -> village in 4.4-6.2 s, #meV shows "AuditorTri", no raw guest id in body (improved) — but a returning session on a wiped world spins on "Zakládám vesnici…" forever with a stale "Ferrogoth" identity pill and no recovery CTA |
| 2 | VILLAGE | PASS | PASS | PASS | FAIL | Empty-slot inspectors show cost+time (warehouse/barracks/field re-verified); builds queue server-side; but #buildQueueDock stays EMPTY during active builds, HQ upgrade inspector still has time (~7 ticků) and NO cost row, warehouse still promises "+250" |
| 3 | MAP | PASS | PARTIAL | PASS | FAIL | Physical tile click opens the sheet and writes selection; BUT the secondary CTA row of the sheet (Scout/Cesta/farm list/blind attack) is UNCLICKABLE — covered by #aurionDock at 1280x800 and by the map-guide-card at 1920x1080 (elementFromPoint proof); unscouted camp offers Raid as primary (contract says Scout); camp raid POSTs quick/raid -> 404 "No village found at specified coordinates" |
| 4 | ARMY | PASS | PASS | PASS | FAIL | Costs/times per unit, militia/scout training + hero awaken all work by click; but the train strip shows "Žádné jednotky ve výcviku" for seconds after a successful click, 2 of 3 rapid militia clicks vanished with NO busy toast this time, and marches dock says "Nic neběží" during every mission |
| 5 | SCOUT-RAID | PASS | PARTIAL | PASS | FAIL | Full chain clicked on world C: scout (report in 3 ticks) -> intel report -> "Zaútočit znovu" -> honest outmatched modal -> "Přesto zaútočit" -> quick/raid 200 -> VICTORY (winner ATTACKER, -3 militia). BUT zero launch ack, attack modal fill 12-15.6 s on aged stack, and the battle report NEVER rendered in Reports ("Zatím žádné reporty" for 60+ s while reports/recent had battle_event winner=ATTACKER in 0.33 s) -> loot display + replay unreachable |
| 6 | EXPEDITION | PASS* | n/a | n/a | n/a | UNVERIFIED this iteration (stack died before the walk); nav item "Výprava" present in More menu post-unlock (*A from menu dump only) |
| 7 | DUNGEON | n/a | n/a | n/a | n/a | UNVERIFIED this iteration; dungeon POI visible on map, chain not walked |
| 8 | RESEARCH | PASS | n/a | n/a | n/a | navResearchBtn flips to display:flex ~3 ticks after first combat (CONTRACT-8 side-effect works); tree/B/C/D not exercised before stack death |
| 9 | MARKET | PASS | FAIL | PASS | FAIL | Marketplace buildable + modal opens from slot (9a OK); but no honest completable trade exists: offer-row "Přijmout" -> /api/game/market/accept 400 cannot_accept_own_offer (raw code in toast), "Vystavit doporučený obchod" silently mints duplicate OWN offers (0 POSTs observed, no toast, no feed event), "Přijmout obchodníka" -> quick/market_accept_npc 200 with no toast and no visible exchange |
| 10 | SEASON | PARTIAL | FAIL | FAIL | FAIL | "Království" appears in More menu after unlock, but physically clicking it left the scene unchanged; #seasonHudPill is display:flex with EMPTY text; no season goals/leaderboard/verdict seen anywhere |

### (b) Verdict per fix

| Fix | Verdict | Evidence |
|---|---|---|
| CONTRACT-8 first-win unlock | **CONFIRMED FIXED** | Raid launched by click at tick 326 (quick/raid 200) -> first_combat_done at tick 328 -> content_arc act=2 (act_2_expand) -> navMarketBtn/navKingdomBtn/navResearchBtn all display:flex at tick 331 (about 2-3 ticks after victory). Troops 12->9 militia, server report winner=ATTACKER. Screens h12-h18, nav samples log |
| CONTRACT-9a market build+open | **CONFIRMED FIXED** | Marketplace built via slot-inspector click (queue entry ready_tick 55, BUILD_FINISHED in feed), built slot -> "💱 Otevřít Tržiště" -> modal with offers (f1, g4 screens) |
| CONTRACT-9b offer accept -> real exchange | **STILL BROKEN** | /api/game/market/accept is now mounted (progress vs iter-2 404 not_found), but the click path cannot complete an honest trade: the listed offer is the player OWN offer ("50 wood -> 30 clay") and accept returns 400 cannot_accept_own_offer surfaced as raw-code toast "Trh: Action rejected: cannot_accept_own_offer"; the NPC offer (30 clay -> 50 wood) was consumed by "Přijmout obchodníka" (quick/market_accept_npc 200) with NO toast, NO feed event and no player-visible exchange; "Vystavit doporučený obchod" is a silent CTA that stacks duplicate own-offers. g3/g4 logs + g4-g7 screens |
| CONTRACT-10 selection survives refresh | **PARTIAL** | Select: physical click writes aurion.map.sel.v1 ({"x":1,"y":-4}) + S.sel + .tile.sel highlight; after reload the app returns to tab=map with S.sel restored and a .tile.sel element present (d3_after_reload) — but the SHEET was not observed re-opened after reload (map-tile-modal absent in probes), and the close->reload leg is weak evidence only (store cleared to null after close + S.sel null after reload, but that reload never finished booting on the degraded stack). Not a clean pass of "highlight + sheet" |

### (c) Regressions vs iteration 2

1. **Battle report rendering** (art. 5): iter-2 read defeat/victory reports and ran the replay; this iteration Reports showed the empty state "Zatím žádné reporty" for 60+ s after a won battle while /api/game/reports/recent returned the battle report in 0.33 s. Report/loot/replay leg now FAILS. (Possibly interacts with stack degradation, but the endpoint was fast while the UI lied.)
2. **Busy-toast consistency** (CONTRACT-4, std 2): iter-2 saw zero silent drops; this iteration 2 of 3 rapid "Vycvičit +5" clicks produced no POST, no toast, no queue entry (militia 7 after 3 clicks = one batch). The busy toast still works elsewhere (awaken, market clicks).
3. **Map sheet clickability** (art. 3): iter-2 reported 3/3 sheet CTAs clickable; this iteration the secondary CTA row is covered at both tested viewports (new overlap with map-guide-card at 1920x1080; dock overlap at 1280x800). Primary CTA remains clickable.

### (d) Remaining findings by severity

#### blocks-loop
- **S1. Progressive /api/game/status degradation kills the game within ~1-2 h of world age.** Measured: 0.096 s (tick 30) -> 6.2-7.7 s (tick ~250-600) -> 36.6 s (tick ~800), reproduced on two consecutive worlds, while /api/health and /api/game/map stay <50 ms. Effects: page boot 30-90+ s behind a "Zakládám vesnici…" spinner, attack modal fill 12-15.6 s, scenes render stale/empty. Restart is the only cure and it wipes the world.
- **S2. AURION.cmd play (and stop+play restart) WIPES the world** — after restart tick=16/30, villages=[], has_village:false for all prior players. Any persistent-strategy promise dies on the owner launcher restart.
- **S3. Returning session on a wiped world = infinite founding spinner.** localStorage session + entry_done survive, UI shows "Zakládám vesnici…" forever with a stale identity pill ("Ferrogoth") and offers no re-entry/retry. Silent fail (std 3, 6). Screen b1_village_desktop (world B).
- **S4. Battle report invisible in Reports** (see regression 1) — the core-loop payoff (loot + replay + "co dál") is unreachable; dock even shows a "Reporty !" badge while the scene claims there are no reports.
- **S5. Map sheet secondary CTAs unclickable** (Scout/blind-attack/Cesta/farm-list): covered by #aurionDock at 1280x800 (hit-test: aurionDock) and by the "Doporučeno" map-guide-card at 1920x1080 (hit-test chain: map-guide-card -> map-tile-modal). The contract promise "Scout (primární) + Útok naslepo (s varováním)" cannot be clicked from the sheet; only the report-driven path works. e4/e6 logs, h1 screen.
- **S6. Camp raid via sheet primary CTA is broken end-to-end**: "⚔️ Nájezd s 17 militií" on the unscouted camp "Raider Outpost" (2|-1) -> modal -> "Spustit nájezd" -> POST quick/raid **404** + EN toast "Nájezd: No village found at specified coordinates". Army stays home, no what-next. (The recommended-camp/report path succeeded, so the 404 is target-type-specific.) e8-e11 logs.
- **S7. Market: no honest completable trade** (CONTRACT-9b above) — three CTAs, none produces a confirmed exchange; one silently mints own-offers, one 400s on them, one 200s with zero feedback.
- **S8. Tour step 6 "Otevři Království" still impossible with a real mouse** (STANDS from iter-2): onboardBackdrop eats the More-button click (elementFromPoint=onboardBackdrop), navKingdomBtn stays display:none/rect 0x0 during the step. a7 logs.

#### confusing
- **C1. Invisible missions STAND**: marchesDock empty + Active Orders "Nic neběží. Začni: Stavět/Cvičit/Průzkum" during the scout mission and the raid (whole army out).
- **C2. Attack modal overflows the viewport** (1920x1080): tactics row and the Počkat/Nejdřív vycvičit/Přesto zaútočit row render below the fold (y about 1115-1274), no scroll affordance; clicking a half-covered tactic hits the backdrop and CLOSES the modal, losing the setup. h15 log.
- **C3. Build queue dock empty during active builds** — the only queue/ETA surface is the taskmaster card; contract promises a visible build queue with times.
- **C4. Kingdom nav click does nothing visible** (scene stayed on Reports empty-state after physical click, 3 s wait). j5 screen.
- **C5. Report CTAs say "Zaútočit znovu / Scoutnout znovu" ("again") on the FIRST scout report before any attack.**
- **C6. Train ack lies for a beat**: after a successful "Vycvičit +5" click the strip renders "FRONTA VÝCVIKU | Žádné jednotky ve výcviku"; pending state arrives only with the next status poll (6+ s on aged stack).
- **C7. Unexplained multi-resource drop**: -106 clay/-162 food/-137 iron/-69 wood within 7 ticks during the market test with zero feed events (upkeep + offer escrow suspected, nothing in UI explains it). UNVERIFIED cause — flagged, not asserted.
- **C8. Unscouted camp primary is Raid, not Scout** (Raider Outpost sheet) — contradicts the art. 3 action hierarchy; the recommended camp correctly shows Scout primary.
- **C9. Onboarding tour appears ~10 s after the village renders** — a fresh player gets a silent empty village first; tour step 2 still claims "Pole ve frontě" even when nothing was queued.
- **C10. HQ upgrade inspector: time but no cost row** (STANDS from iter-2).

#### cosmetic
- **K1. i18n EN/raw leaks in CS** (STANDS, new instances): toast "Nájezd: No village found at specified coordinates", toast "Trh: Action rejected: cannot_accept_own_offer", market offers "50 wood -> 30 clay", map sheet footer "scout · 1 ticků cesty · unknown" (EN "unknown"/"medium" + wrong plural "1 ticků"), attack modal mixes "Riziko: medium" with Czech labels, button "⚡ Probud velitele" (missing ď).
- **K2. Doubled emoji "🔭 🔭 Průzkum (5,0)"** (STANDS).
- **K3. #seasonHudPill visible but empty** (STANDS).
- **K4. Warehouse inspector still promises "+250"** (delta not re-measured this iteration; iter-1/2 measured +200).
- **K5. "Reporty !" dock badge over an (incorrectly) empty reports scene** — badge and scene disagree.

### Not re-tested this iteration (still open from iter-2, no new evidence)
Expedition step-lag/claim-flap/EN scenes/missing report; dungeon key chain + headline-vs-body lie + empty tactic stat rows; research B/C/D (tree progress); auto-replay modal hijack (did NOT reproduce in 3 post-battle boots — weak signal it may be fixed, not asserted); commander state lag; mobile clipping; warehouse cap delta; EN full pass.

### What improved since iteration 2 (for fairness)
- CONTRACT-8 chain is real: first raid victory -> Act 2 + market/kingdom/research nav within ~2-3 ticks — the Act-1-forever trap (iter-2 finding 2) is gone.
- /api/game/market/accept exists and own-offer rejection is at least surfaced in a toast (vs silent 404 before).
- Entry is clean and fast; the raw guest id is gone from the fresh village header/body.
- Scout report intel + the outmatched attack modal (recommended count, gate size, expected losses, "Přesto zaútočit" secondary) are honest and well-written.
- The scout-report advice ("Natrénuj 2 milici", 12+2 >= gate 13) is now numerically consistent with the modal gate (iter-1/2 contradiction largely resolved).

## CONTRACT AUDIT 2026-07-17 (iteration 4 — full re-walk)

Auditor: independent playtester subagent (Playwright / tools.ui_evidence_v1, physical mouse clicks for all verdicts).
Stack: REAL launcher at http://127.0.0.1:8080, ONE fresh world for the whole audit (workdir deleted before start; player guest_00002 "AuditorCtyri", faction Ferrogoth). World age at finish ~75 min / tick ~1050 — no stack death, no world loss (persistence fix held). dev/tick 403 — all waits real (3 s tick). Locale: CS main pass + EN spot pass + mobile 390x844 spot pass. Evidence: reports/ui_review/playtest_20260717_iter4/*.png (a1..k4) + run logs quoted inline. All 10 articles physically walked this iteration (iter-3 gaps 6 and 7 closed).

Console note: the recurring "404 Failed to load resource" console error in my logs is a harness artifact (session-injection navigates to a nonexistent URL first); product pages were otherwise console-clean across all walks.

### (a) Contract table — articles 1-10 x A/B/C/D

| # | Article | A | B | C | D | One-line verdict |
|---|---------|---|---|---|---|------------------|
| 1 | ENTRY | PASS | PASS | PASS | FAIL | Name+faction+doctrine to own village in 3.4 s, #meV shows "AuditorCtyri"; but raw "guest_00002 · Ferrogoth" sits in the village identity strip (desktop+mobile, CS+EN — k1/k3 screens) and the header pill shows the faction, not the chosen name |
| 2 | VILLAGE | PASS | PASS | PASS | FAIL | Empty granary slot: cost+time+impact; barracks/forge built by click with toast+queue row; but HQ inspector still has time and NO cost row (b10), warehouse promises "+250" while measured Lv0-Lv1 delta was +200 (cap 1500 to 1700), and EVERY field card shows the village TOTAL rate (all 4 lumberjacks say "+7/tick") |
| 3 | MAP | PASS | PARTIAL | PASS | FAIL | Tile click opens sheet; selection incl. re-opened sheet survives reload (fix confirmed); but the secondary CTA row (Cesta/farm list/Pruzkum/Zautocit naslepo) is unclickable at BOTH 1280x800 (covered by #aurionDock/.tab) and 1920x1080 (physical Pruzkum click just closes the sheet — c6/c7); unscouted camp primary is Raid, contract says Scout |
| 4 | ARMY | PASS | PASS | PASS | FAIL | Honest soft-lock ("Nejdriv postav kasarna" + path); unit cards show per-unit cost+time; militia/scout/hero all trained by click; but 1 of 3 rapid "Vycvicit +5" clicks vanished with no busy toast (2 POSTs for 3 clicks), toast says "Vycviceno" (past tense) for a queued batch, and hero-awaken toast leaks dev-speak "pripadne posun tick" |
| 5 | SCOUT-RAID | PASS | PASS | PASS | FAIL | FULL chain clicked: scout (launch ack toast — new, improved), intel report in under 3 s, "Zautocit znovu", honest outmatched modal, wheel-scroll, "Presto zautocit", quick/raid 200, VICTORY, report card with loot chips + replay CTA renders in 3 s. D fails: modal launch row is below the 800px fold with NO scroll affordance (scrollIntoView no-op; only mouse wheel works — e12 vs e16), report headline/body EN in CS ("Ironfang Marauders broken · Losses: 4 militia"), battle resolved ~4 s after launch while the modal promised 4 ticks travel, marchesDock empty during the march, and the post-victory overlay stack hijacks clicks (V1 below) |
| 6 | EXPEDITION | PASS | PASS | PASS | FAIL | More/Vyprava; hall lists expeditions with key/resource/XP rewards+risk+travel; send, arrive, "Spustit expedici", 3 branching choices, "Vyzvednout odmeny", dungeon key 0 to 1, hero L1 to L3 — all by click. D fails: choice labels EN in CS ("Force the stone door", "Push deeper", "Open the chest"), toast leaks raw id "Velitel vyslan — tutorial_keyrun", ETA shows "? ticku", each step stays clickable-stale ~4-5 s after resolving (double-click gives "Tahle akce ted nejde provest"), and NO expedition report appears in Reports |
| 7 | DUNGEON | PASS | PARTIAL | PASS | FAIL | Map POI sheet, "Najezd s X militii · Dungeon Tier 1", tactic modal, "Vstoupit do dungeonu", key consumed, fight resolves with animated replay. B partial: both runs LOST (8 and 3 militia vs tier 1), so gear drop / equip / stronger-in-combat leg is UNVERIFIED this iteration (not falsified). D fails: report headline says "Kobka procistena" while the body says "Dungeon raid repelled (room 1)" — the payoff LIES; body EN + self-referencing "See Reports"; raw quest ids in report feed ("t2_found_village", "t2_complete_dungeon_run"); tactic chips render raw "approach:/clash:/morale:" with no values |
| 8 | RESEARCH | PASS | FAIL | PASS | FAIL | Nav item present post-unlock (vs-hidden finding from iter-3 GONE); locked state honest ("Postav Kovarnu…", slot inspector, build, tree unlocks: 10 nodes, tiers, deps, effect text); "Spustit vyzkum" POSTs 200 and shows "Probiha Remeslne metody · zbyva 5 ticku". FAIL: ~25 ticks later the research had silently VANISHED — node back to "Dostupne", status research null, no completion report, no visible effect anywhere; toast also leaks raw id "Vyzkum spusten: economy_craft_artisan" (i5 vs i6 screens) |
| 9 | MARKET | PASS | FAIL | PASS | FAIL | More/Trh opens the modal with an honest locked state; but the market is UNBUILDABLE: "Postavit trziste" (market-build-first-cta) produces 0 POSTs/0 toast and only focuses the village market slot, whose inspector is EMPTY (h6); clicking the slot loops back to the modal; even a diagnostic API quick/build?building=market (200, queued) never materializes (buildings unchanged 60+ ticks). Trading CTAs never render, so no trade is possible on a fresh world. REGRESSION vs iter-3 (market was slot-buildable then) |
| 10 | SEASON | PARTIAL | FAIL | FAIL | FAIL | "Kralovstvi" item exists in More but its click changes nothing and switchTab('kingdom') is a no-op (no kingdom scene registered — j1/j3); a "Sezona · zbyva N ticku" row exists in the More hub but clicking it does nothing; the season actually ENDED during the audit (counter 7 ticku, then silently reset to 997) with NO verdict, NO modal, NO report; #seasonHudPill is still visible and EMPTY |

### (b) Verdict per fix

| Fix | Verdict | Evidence |
|---|---|---|
| CONTRACT-11a status latency does not degrade with world age | **CONFIRMED FIXED** | curl /api/game/status: 0.005 s (tick ~60), 0.25-0.39 s mid-run, 0.19 s at tick ~1050 / world age ~75 min (3 consecutive samples); /api/health 0.005 s, /api/game/map 0.02 s; attack modal filled in ~1 s at tick 424 (vs 12-15.6 s iter-3); zero stack restarts needed |
| CONTRACT-11b world survives launcher restart | **CONFIRMED FIXED** | AURION.cmd stop + play at tick 1029; post-restart tick 1034 (continues, no reset to ~16), has_village true, buildings/troops/hero level 3 all preserved, UI boots into the same village |
| CONTRACT-9c own offer chip "Tvoje" / trader accept | **STILL BROKEN (blocked upstream)** | Cannot be exercised at all: the market building can no longer be built by ANY click path (see art. 9), so marketLvl stays 0 and the "Vystavit doporuceny obchod"/"Prijmout" UI never renders. The 9c fix itself is unverifiable; the chain regressed one link earlier |
| CONTRACT-10 selection + sheet survive reload | **CONFIRMED FIXED** | Sheet open on camp (2,-1); reload; within ~1 s: tab=map, S.sel fully restored, .tile.sel highlight present, sheet RE-OPENED with identical content (c3 vs c4). Clean pass on a healthy stack |
| S4 battle report renders in Reports | **CONFIRMED FIXED (root cause was a separate bug, still open)** | Victory at tick ~428; Reports tab rendered the full battle card in 3 s: winner, losses, loot chips (+120 x4), "Vynosny najezd: +456", replay CTA (e18/e22). iter-3 symptom is explained by a STILL-PRESENT bug: booting with last-tab=reports leaves #primaryScene stuck on "Zakladam vesnici…" forever (24+ s observed, status loaded, has_village=true) until the player clicks the Reporty nav tab again (e10/e11) |

### (c) Regressions vs iteration 3

1. **Market unbuildable (art. 9 B)** — iter-3 built the marketplace via the village slot inspector; now the slot inspector is empty, the modal CTA is a dead loop, and even an engine-queued market build never lands. Market trading (incl. the 9c fix) is unreachable on a fresh world.
2. **Post-victory invisible overlay stack** — iter-3 noted the auto-replay hijack "did NOT reproduce"; this iteration it reproduces on EVERY boot after a won battle: #victoryMoment (z=80) plus an auto-opened INVISIBLE #replayModalOverlay (z=100, pointer-events auto) sit over the whole app; the visible victory card buttons are NOT hit by clicks (elementFromPoint lands on invisible replay controls); the first click anywhere goes to the invisible replay viewer, "Vyzvednout odmenu" works only on the SECOND click, Escape hides visuals but leaves the click-eating overlay. In EN locale my locale-keyed dismissal failed entirely, leaving both overlays up (p11 log). Persisted across many reloads for ~40 min.
3. **Research start evaporates (art. 8 B)** — new failure this iteration (iter-3 never exercised B): started research acknowledged, then silently gone ~25 ticks later with no completion, no report, no effect.

### (d) Remaining findings by severity

#### blocks-loop
- **V1. Post-victory overlay stack makes the win payoff a click-lottery** (regression 2 above). Player-visible symptoms: replay/claim/report CTAs dead on first click, whole scenes (map, reports) unclickable after a won battle until accidental double-clicking clears two invisible layers; reproduced on every boot of a world with a won battle. Screens e19/e23/e25/e26, hit-test chains logged (#victoryMoment.victory-overlay.victory-scene-bleed, .replay-modal-footer).
- **M1. Market unbuildable, article 9 dead end-to-end** (regression 1 above). h1/h4/h6 screens; POST log empty on both CTA clicks; diagnostic engine build queued 200 at tick 919, buildings unchanged at tick 983+.
- **R1. Research silently lost after start** (regression 3 above). i5 (Probiha … zbyva 5 ticku) vs i6 (node Dostupne again, status research null, no report).
- **SE1. Season has no end verdict** — season rolled over mid-audit (7 to 997 ticks remaining) with zero player-visible output; no goals/leaderboard/verdict clickable anywhere; kingdom scene does not exist (switchTab no-op). j1/j3/j4 + logs.
- **S8. Tour step 6 "Otevri Kralovstvi" still impossible with a real mouse** (STANDS from iter-2/3): onboardBackdrop eats the More click (hit-test chain #onboardBackdrop), navKingdomBtn stays 0x0; the backdrop click silently ends the tour instead. a7_onboard-step-6/a8 screens.
- **RB1. Boot with last-tab=reports strands the player on "Zakladam vesnici…"** — permanent founding shell over the reports scene (status loaded, has_village true); recovery only by re-clicking the Reporty nav tab. Looks identical to a dead app. e10/e11.

#### confusing
- **C-A. Attack modal launch row below the fold at 1280x800 with no scroll affordance** — scrollIntoView does nothing, only mouse wheel scrolls the modal; buttons at y~1260 in an 800px viewport, hit-test unclickable (e6/e12/e16). iter-3 C2 variant, now measured at the default desktop preset.
- **C-B. Stale "Bitva vyresena — Zobrazit report / Vyzvednout odmenu" toast re-fires on every boot and after unrelated actions 600+ ticks after the battle** — including on mobile where it covers the taskmaster CTA (k3), and mid-expedition (old battle loot toast re-shown with +120 numbers).
- **C-C. Invisible missions STAND** (iter-3 C1): marchesDock vis:false during the whole scout mission AND the raid march; Active Orders shows "Nic nebezi" while the army is out.
- **C-D. Dungeon defeat is announced as success** — headline "Kobka procistena" + green check over body "Dungeon raid repelled (room 1)" (g8/g9). Key + 5 militia lost, player told cleared.
- **C-E. Instant combat resolution contradicts promised travel** — raid loot toast ~4 s after launch while the modal promised "Doba cesty: 4 ticku"; scout honored travel, raid did not visibly.
- **C-F. Unscouted camp primary is Raid, not Scout** (STANDS, c3); Scout secondary is the one buried in the unclickable row.
- **C-G. Field cards each display the village TOTAL production for their resource** (+7/tick on all four lumberjack cards, +2 on all five clay pits) — 4x over-promise at a glance (p2b slot dump).
- **C-H. Training ack lies for a beat + silent drop** — "Vycviceno 5x" toast for a queued batch; 1 of 3 rapid clicks produced no POST/no toast/no queue entry (d5). Separately, 4 later militia+5 clicks with 1.6 s gaps yielded 0 trained militia 6 min later (p7f log) — UNVERIFIED whether drop or my scene state, flagged for a targeted retest.
- **C-I. Repeated taskmaster claim clicks produced 7 reports "Odmena za ukol vyzvednuta: t2_complete_dungeon_run."** — if each wrote a reward, that is a duplicate-mint (exactly-once) violation; UNVERIFIED (resource deltas not isolated). Needs a targeted engine test.
- **C-J. HQ upgrade inspector: time but no cost row** (STANDS from iter-2/3, b10).
- **C-K. Tour step 2 still claims "Pole ve fronte" when nothing was queued** (STANDS); tour otherwise appears instantly now (improvement vs iter-3 10 s gap).
- **C-L. Expedition step UI stays stale-clickable ~4-5 s after each choice**; second click errors "Tahle akce ted nejde provest" with no what-next.
- **C-M. Mobile map shows "Nacitam mapu…" over an empty dark grid ~4 s after tab switch** (k4) — loads eventually, but the map-never-a-blank-spinner rule is violated for that window.

#### cosmetic
- **K-A. Raw "guest_00002 · Ferrogoth" identity strip in village scene** (STANDS; desktop+mobile, CS+EN).
- **K-B. EN/raw leaks in CS locale (collected this iteration):** battle report headline+body (Ironfang Marauders broken · Losses/Survived/Loot/First blood), victory card body + Loot chain copy, expedition choice labels, next-action chip (Cil: Claim reward for "Build Crop Field Level 1"), map footer "scout · 1 ticku cesty · unknown" (EN words + wrong plural), attack modal "Riziko: medium" beside "Stredni riziko", toasts with raw ids (tutorial_keyrun, economy_craft_artisan), report body raw quest ids (t2_found_village, t2_complete_dungeon_run), tactic chips "approach:/clash:/morale:".
- **K-C. Doubled telescope emoji on the sheet primary Scout CTA** (STANDS, e1).
- **K-D. #seasonHudPill visible and empty** (STANDS).
- **K-E. Warehouse "+250" vs measured +200** (measured this iteration: cap 1500 to 1700 after Lv1).
- **K-F. Expedition hall "Velitel na ceste · ? ticku"** placeholder ETA.
- **K-G. Resource HUD cards overlap the scene heading at 1280x800** — the 4th (food) card floats over the Reporty title (e22/e23 top-left).
- **K-H. EN pass otherwise clean** — no Czech strings found in EN locale on village/reports (k1/k2); mobile 390x844: no horizontal overflow, nav dock fully in viewport (k3).

### Not verified this iteration (honest gaps)
- Dungeon WIN path (gear drop, equip, visible combat bonus): both physical runs lost; army rebuilding attempts did not land in budget. Art. 7 B remains PARTIAL, not falsified.
- S6 camp-raid 404 (no_village_at_coords): the Raider Outpost raid was never launched to resolution this iteration (sheet reached, launch not clicked) — iter-3 finding neither confirmed nor cleared.
- CONTRACT-9c UI specifics (chip "Tvoje", no self-accept): unreachable, see M1.
- Duplicate-claim mint (C-I): flagged, not proven.

### What improved since iteration 3 (for fairness)
- The two killer infrastructure bugs are gone: no status-latency death over 75 min (11a) and the world survives launcher restarts (11b). One world lasted the entire audit — first time across 4 iterations.
- Map selection + sheet restore after reload is a clean pass (CONTRACT-10).
- Battle report + loot + replay CTA render in Reports within seconds (S4) — the core-loop payoff is visible again.
- Scout/expedition launches now have explicit acks (odeslana, Expedice spustena, Velitel vyslan).
- Research nav is no longer vs-hidden; the locked/forge/tree/start chain is walkable end-to-end by clicks.
- Expedition article (6) walked end-to-end for the first time since iter-2: send/arrive/start/choices/claim/key all work by click.

## CONTRACT AUDIT 2026-07-17 (iteration 5 — full re-walk)

Auditor: independent playtester subagent (Playwright / tools.ui_evidence_v1, physical mouse clicks for all verdicts; toast element = #toast — see method notes for two retracted early probes).
Stack: REAL launcher at http://127.0.0.1:8080, ONE fresh world for the entire audit (serve_and_smoke workdir deleted before start; player guest_00003 "AuditorPet", faction Sylvan, doctrine wind). World age at finish ~110 min / tick ~1060 — no stack restart needed. dev/tick 403 — all waits real (3 s tick). Locale: CS main pass + EN spot + mobile 390x844 spot + 1920x1080 spot. Evidence: reports/ui_review/playtest_20260717_iter5/*.png (163 screenshots, referenced inline) + run logs quoted inline. All 10 articles physically walked.

### (a) Contract table — articles 1-10 x A/B/C/D

| # | Article | A | B | C | D | One-line verdict |
|---|---------|---|---|---|---|------------------|
| 1 | ENTRY | PASS | PASS | PASS | FAIL | Name+faction+doctrine to own village in 5.3 s, "AuditorPet" in #meV, console clean; but raw "guest_00003 · Sylvan" still sits in the village identity strip and the Reports dock shows a "!" badge before the player has done anything |
| 2 | VILLAGE | PASS | PASS | PASS | FAIL | Warehouse/market/barracks inspectors show cost+time+impact, build CTA acks in 0.19 s, market+barracks+kovarna all built by click; but HQ upgrade inspector STILL has no cost row, warehouse promises "+250" and delivers +200 (cap 1500 to 1700, re-measured), the build-queue dock element is absent during active builds ("Fronta ?" with a literal question mark), and a FALSE "Svet se nehybe (tick 123) — restartuj launcher" banner appeared while ticks were demonstrably advancing |
| 3 | MAP | PASS | PASS | PASS | FAIL | Tile click opens the sheet 3/3, drag pans without deselecting, selection + re-opened sheet survive reload (CONTRACT-10 holds); but the secondary CTA row (Cesta/farm list/blind attack) is UNCLICKABLE at BOTH 1280x800 (hit: #aurionDock / tab icons) and 1920x1080 (hit: SUMMARY element), dungeon POI tiles render as a bare emoji with no label, footer "scout · 1 ticku cesty · unknown" EN+wrong plural, doubled telescope emoji |
| 4 | ARMY | PASS | PASS | PASS | FAIL | Unit cards show per-unit cost+time ("2 Jil · 1 Jidlo · 1 Zelezo · 2 Drevo · vycvik 2 tiku"), train acks with toast, hero awaken works by click; but ~1 in 4 spaced physical clicks is SILENTLY swallowed (militia 4->3 POSTs twice, scout-train first click dead with clickable hit-test), toast says "Vycviceno" (past tense) for a queued batch, marches dock says "Zadne pochody — vesnice je v klidu" while the scout/army is out, "(⚡ Probud velitele" missing diacritics |
| 5 | SCOUT-RAID | PASS | PASS | PASS | FAIL | FULL chain by click on one world: train scout -> scout (200) -> intel report ("Opevneny tabor — Ma stredni obranu · +2 Drevo") -> "Najezd na cil" -> honest modal (Doporuceno 16, Nizke riziko, 5 ticku cesty) -> wheel-scroll -> "Spustit najezd" -> VICTORY 27v11 (-1/-10) -> battle card with loot chips "+120 x4 · Vynosny najezd: +474" -> "▶ Prehrat replay" opens turn-by-turn replay and closes cleanly. D fails: launch row at y=1325 in the 800px viewport (no scroll affordance, only mouse wheel), report/victory bodies EN in CS, "Riziko: low" beside "Nizke riziko" |
| 6 | EXPEDITION | PASS | PASS | PASS | FAIL | More -> Vyprava; hall lists key/reward/risk/travel per expedition; send -> arrive -> "Spustit expedici" ("Expedice spustena") -> 3 branching choices -> "Vyzvednout odmeny" -> "Expedice dokoncena" -> dungeon key 0->1 (HUD "🗝️ 1"), hero XP +4 — all by click, twice. D fails: scene text + all choice labels 100% EN in CS ("A merchant points you…", "Force the stone door"), raw id "tutorial_keyrun" in the modal header, send click has NO ack toast, choice clicks have no ack and stay stale-clickable (a re-click fires a SECOND game/command POST — duplicate-application risk, unverified), the arrival-banner "Spustit expedici" CTA is still buried UNDER the resbar (hit: res-need), and NO expedition report ever appears in Reports |
| 7 | DUNGEON | PARTIAL | PASS | PASS | FAIL | FIRST DUNGEON WIN across all iterations: map POI (3,-5) sheet ("Najezd s 27 militii · Dungeon · Tier 1") -> tactic modal -> "Vstoupit do dungeonu" -> ack toast "(3,-5) Taktika: Agresivni natlak" -> room 1 CLEARED, 0 losses, honest report (headline matches body on a win). A partial: the always-visible key-HUD badge is UNCLICKABLE (covered by the locale switcher — hit "BUTTON.on"), and the hub's own "Prohledat mapu" CTA switches to the map but highlights NOTHING while the hub text lies "V dosahu neni dungeon" (7 dungeons in S.map, nearest 6 fields away). D fails: NO GEAR DROP after the win (hero inventory {} and gear_by_role {} — the gear->equip->stronger contract leg is still unproven after 5 iterations), dungeon_keys FLIP-FLOP 1->0->2->0 with no spend, tactic detail still renders raw empty "approach:/clash:/morale:", next_hint EN |
| 8 | RESEARCH | PASS | FAIL | PASS | FAIL | CONTRACT-18 reachability works: More -> Vyzkum post-first-combat, honest locked state, panel's own "Postavit Kovarnu" CTA focuses the slot and the build lands, tree shows 10 nodes with tiers/deps/effect text, "Spustit vyzkum" -> research_active=true, finish_tick 536 (started 532). R1 STILL BROKEN: by tick 599 the research had VANISHED — active False, queue [], node back to "Dostupne", completed=null, no report, no visible effect anywhere |
| 9 | MARKET | PASS | PASS | PASS | FAIL | CONTRACT-13 CONFIRMED FIXED on a fresh world: marketplace built via slot-inspector click (POST quick/build, CTA disabled in 0.19 s, slot renders "Trziste · Lv1"); "Otevrit Trziste" -> modal; "Prijmout obchodnika" -> 200 + toast "Obchod dokoncen" + REAL exchange (wood -~50, clay +30 net of production); "Vystavit doporuceny obchod" -> toast "Nabidka vystavena" + own offer listed with "Tvoje" chip (9c fixed). D residue: offer text "50 wood -> 30 clay" EN resource names in CS |
| 10 | SEASON | PASS | PARTIAL | PASS | FAIL | "Kralovstvi" click now opens a REAL hub (iter-4 noop is gone): cards Sezona ("zbyva 949 ticku"), Poradi ("Tvoje pozice #1"), Dungeony, Rally, Ukoly, Trziste. B partial: season goals/score-growth/end-verdict not verifiable this iteration (949 ticks left; iter-4 saw a rollover with NO verdict — still unresolved). D: #seasonHudPill is still visible and EMPTY |

### (b) Verdict per fix

| Fix | Verdict | Evidence |
|---|---|---|
| CONTRACT-14 victory card once, no auto-replay | **CONFIRMED FIXED (boots), one live-moment nuance** | Correct-method test (ONE browser context, localStorage preserved): victory card shown once, all 3 card buttons clickable on FIRST physical click ("Vyzvednout odmenu" claim worked first click), after dismissal reloads 1+2 show victory vis:false + #replayModalOverlay exists:false, village-tab hit-test OK, first slot click opens the inspector ("Velitelstvi"). No invisible click-eater on any boot. Nuance: at LIVE battle resolution the replay viewer still auto-opens VISIBLY on top of the victory card (both vis:true simultaneously) — closeable via "Zavrit", but the first click at that moment goes to the replay, not the card. Boot behavior is clean; the resolution moment is not. (c14_reload1/2, a5c_after_battle logs) |
| CONTRACT-15 boot on Reports tab | **CONFIRMED FIXED** | aurion.tab.v1=reports + boot: Reports scene rendered in 1.8 s (tab=reports, full filter bar + cards, no founding spinner). c15_boot_reports |
| CONTRACT-18 research reachable | **CONFIRMED (reachability); R1 body still broken** | Research nav visible in More after first combat; tree + "Postavit Kovarnu" + "Spustit vyzkum" all work by click. But see R1 below — article 8 B still FAILS |
| CONTRACT-13 market buildable on fresh world | **CONFIRMED FIXED** | Slot inspector shows cost ("Jil 5, Jidlo 2, Zelezo 5, Drevo 5, ~5 ticku") + enabled CTA; click -> POST quick/build?building=market, ack 0.19 s, queue entry ready_tick 127, slot renders "Trziste · Lv1"; trading then works end-to-end (see art. 9). a2_insp_market, a2_market_built |
| R1 research evaporation | **STILL BROKEN** | Started by click at tick 532 (research_active=true, queue economy_craft_artisan finish_tick 536); at tick 599: research_active=False, research_queue=[], catalog node status back to "available", completed=null, NO completion report in Reports, no effect surfaced anywhere. a8_research_started vs a8_research_after_completion |
| SE1 season verdict + kingdom noop | **PARTIAL** | Kingdom noop is FIXED: physical "Kralovstvi" click opens a hub modal with Sezona/Poradi/Dungeony/Rally/Ukoly/Trziste cards (a10_kingdom_hub_full). Season END verdict remains UNVERIFIED — 949 ticks left this audit; the iter-4 observation (rollover with no verdict) is neither cleared nor re-reproduced. #seasonHudPill still visible+empty |

### (c) Regressions vs iteration 4

1. **Status latency degradation is partially back (S1 family).** At world age ~105 min: /api/game/status 4.5-6.9 s on 3 consecutive samples, beta/start 7.8 s, while /api/health stays 10 ms — then a fourth status sample dropped to 0.23 s. Spiky, not monotonic (iter-4 measured a steady 0.19 s at the same age and called 11a fixed). A FALSE "Svet se nehybe — restartuj launcher" banner already fired at tick 123.
2. **Server-state flip-flop on reads (NEW).** dungeon_keys oscillated 1 (tick 883) -> 0 (tick 951) -> 2 (tick 980) -> 0 (~tick 1050) with NO dungeon entered and no spend; keys_owned and salvage_shards flickered too; the dungeon entry at keys=0 still succeeded. research_active flickering False (R1) fits the same pattern. Player-visible effect: the key HUD, hub key counts and research progress cannot be trusted tick to tick.
3. **Silent click drops got worse / better characterized.** Two independent surfaces, request-level evidence: militia "Vycvicit" 4 spaced clicks -> 3 POSTs (twice, 2.0-2.8 s gaps), scout-train first click dead (hit-test clickable:true, disabled:false, zero requests; identical retry click -> 200). No busy toast on the dropped clicks. Iter-4 saw 1-of-3 once; this iteration it is reproducible ~25% on first clicks.

### (d) Remaining findings by severity

#### blocks-loop
- **R1. Research silently evaporates after start** (art. 8 B) — see fix table. The one article that cannot be completed by clicking.
- **FF1. State flip-flop** (regression 2) — keys/research/shards oscillate between reads; economy state as shown to the player is untrustworthy. Likely shared root cause with R1 and possibly with the false "Svet se nehybe" banner.
- **G1. No gear drop after a WON dungeon room** (art. 7 D) — hero inventory {} and gear_by_role {} after "Dungeon room cleared". The contract chain "gear drop -> nasadit -> viditelne silnejsi" has never been observed in 5 iterations (4x no win, 1x win with no drop). If drops only start in deeper rooms, no UI says so.
- **K1. The only always-visible dungeon entry (key-HUD badge) is unclickable** — covered by the locale switcher at 1280x800 (elementFromPoint = locale "BUTTON.on"); synthetic click opens the hub fine. Std 1 dead CTA by overlap.
- **K2. Dungeon hub misleads and its CTA is a visual no-op** — hub says "V dosahu neni dungeon — prohledej mapu" while 7 dungeon POIs exist in S.map (nearest 6 fields); "Prohledat mapu" switches to the map tab but selects/highlights nothing and POI tiles are unlabeled emoji — a new player cannot find a dungeon from here.
- **C4. ~25% silent click drops** (regression 3) — std 2, hits every article.
- **S1b. Latency spikes on aged world** (regression 1) — 5-8 s status/beta-start spikes at ~105 min.

#### confusing
- **C-A STANDS. Attack modal launch row below the fold** at 1280x800 (launch button y=1325; only mouse-wheel scroll reaches it).
- **B-A STANDS (iter-2 #11). Expedition arrival banner CTA under the resbar** — "Spustit expedici" at y=24 hit-tests to res-need; 24 physical clicks did nothing (the duplicate hall CTA works when scrolled into view).
- **C-C STANDS. Invisible missions** — marches dock "Zadne pochody — vesnice je v klidu" during both the scout mission and the raid march.
- **E-1. Expedition send has no ack toast** (#toast stayed empty 5 s; POST fired); choice clicks have no ack, stay stale-clickable, and a re-click POSTs a second game/command (duplicate application unverified — needs an engine exactly-once test).
- **E-2 STANDS. No expedition report in Reports** after two completed expeditions.
- **Q-1. Quest-claim button re-fires** — "Vyzvednout odmenu" stayed clickable and POSTed game/quests/claim repeatedly; the feed shows "Odmena za ukol vyzvednuta ×7: t2_build_workshop" (duplicate-mint still unproven, exactly-once test needed — iter-4 C-I stands).
- **V-1. Build queue dock element absent during active builds**; the rail shows "Fronta ?" with a literal question mark; taskmaster card is the only queue/ETA surface.
- **T-1. Stale battle-loot toast re-fires on unrelated clicks** — clicking the expedition send button ~250 ticks after the battle popped "Korist: 120 clay…" (iter-4 C-B stands).
- **S-5 STANDS (both viewports now). Map sheet secondary CTAs unclickable** — 1280x800 hit: #aurionDock/tab icons; 1920x1080 hit: SUMMARY.
- **M-1. Dungeon/POI tiles unlabeled** — bare emoji, name appears only after opening the sheet; camps DO show names.
- **W-1. False world-stalled banner** — "Svet se nehybe (tick 123) — restartuj launcher" while ticks advanced 123->148; also dev-speak ("restartuj launcher") in player copy.

#### cosmetic
- **K-A STANDS.** Raw "guest_00003 · Sylvan" identity strip (CS+EN, desktop+mobile).
- **K-B STANDS, re-collected.** EN/raw leaks in CS: victory card + battle report bodies ("Ironfang Marauders broken · Losses: 1 militia…"), expedition scenes/choices, market offers ("50 wood -> 30 clay"), map footer ("scout · 1 ticku cesty · unknown"), "Riziko: low" beside "Nizke riziko", motto "Scout→Strike→Loot→Grow", raw ids tutorial_keyrun / t2_build_workshop / t2_hold_the_line / t2_npc_win, dungeon next_hint EN, empty "approach:/clash:/morale:" chips.
- **K-C STANDS.** Doubled telescope emoji "🔭 🔭 Pruzkum (5,0)".
- **K-D STANDS.** #seasonHudPill visible and empty.
- **K-E CONFIRMED by measurement.** Warehouse promises "+250", caps moved 1500 -> 1700 (+200).
- **K-F.** "⚡ Probud velitele" missing diacritics; "Vycviceno" past tense for a queued batch.
- **Clean:** EN locale pass found no Czech leaks on village/reports; mobile 390x844 has no horizontal overflow and the map renders in 1.3 s; console clean across ~20 sessions (only a 400 on a 0-scout scout attempt and one transient 500 on expedition detail).

### Not verified this iteration (honest gaps)
- Season end verdict (SE1 core) — season had ~949 ticks left; not observable.
- Gear equip + visible combat bonus — blocked by G1 (no drop).
- Tour step 6 "Otevri Kralovstvi" with a real mouse (S8) — onboarding not re-run this iteration (session injected with tour done); iter-4 finding stands untested.
- Dungeon defeat headline-vs-body lie (iter-4 C-D) — this run WON, so the defeat presentation was not exercised.
- Duplicate application of expedition choices and quest claims — flagged, needs engine-level exactly-once tests, not click evidence.
- beta/start latency at world start was not sampled (only at ~105 min: 7.8 s).

### Method notes / retractions (for honesty)
- Early ack probes read a nonexistent "#toastHost" element; the real toast host is "#toast". All "no ack toast" claims made before that discovery were retracted and re-tested; the surviving claims (expedition send, expedition choices) used the correct element.
- Two long "dead CTA" episodes were HARNESS artifacts, not product bugs: 25x "Poslat velitele" clicks hit a button at y=1076 outside the 800px viewport, and 24x "Spustit expedici" clicks hit the COVERED arrival-banner clone instead of the working hall button. The covered banner itself is a real finding (B-A); the hall CTAs work when scrolled into view.
- CONTRACT-14 initially looked broken because each fresh browser context wiped localStorage (aurion.victory_shown.v1); re-tested correctly in one context with reloads — fixed.
- The p2c "barracks/warehouse CTA click produced no POST" observations are treated as unproven (listener timing); both buildings did get built. The militia and scout-train drops are request-level proven.

### What improved since iteration 4 (for fairness)
- Market article went from dead-end to fully working: build -> open -> NPC trade with real resource movement -> own offer with "Tvoje" chip. First honest trade across all iterations.
- First dungeon WIN ever recorded: entry ack, tactic modal, room-1 clear, report headline consistent with the body.
- The post-victory overlay stack (iter-4 V1) is gone on boots: victory card once, replay only by explicit click, first click lands where aimed.
- Boot on the Reports tab renders Reports (RB1 fixed).
- Kingdom is a real hub with season countdown and rank, not a no-op.
- Research is reachable and startable by click (CONTRACT-18) — only the completion leg (R1) remains broken.
- One world survived the whole ~110 min audit; no restart needed despite the latency spikes.

### Acceptance status
NOT PASSED. 9 of 10 articles are now walkable end-to-end by clicking (article 8 fails at B), but D (honesty) fails on every article and two systemic issues (state flip-flop FF1, silent click drops C4) violate the universal standard everywhere. The contract requires a zero-violation walk twice in a row, EN and CS.
