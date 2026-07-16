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
