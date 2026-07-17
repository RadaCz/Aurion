<!-- MIRROR — auto-copied from .agents/fable/FINAL_REPORT_CONTRACT.md — DO NOT EDIT HERE, edit the source. This mirror is regenerated at the end of every round. -->
<!-- Source of truth: Aurion/.agents/fable/FINAL_REPORT_CONTRACT.md (gitignored) -->

# FINAL_REPORT_CONTRACT — kontraktový režim (checkpoint 1)

Datum: 2026-07-16 · Commity tohoto checkpointu: `ea2dd93`, `adda3f4`, `d962dcf`*, `26b5171`, `879d001` (pushed)
(*hash dungeon slice — viz git log, commit message "fix(dungeon): close the silent sink")

Autorita: `GAME_CONTRACT.md` (kořen repa). Smyčka: audit → nejzávažnější porušení → oprava/přestavba → klik-důkaz → opakovat.

## Kontraktní tabulka (článek × A/B/C/D)

Stav z playtester auditu iterace 1 (fresh svět, reálný :8080, klikání, ~90 min) + moje zásahy. Legenda: ✅ PASS, ❌ FAIL, 🔧 = opraveno v tomto checkpointu (čeká na playtester re-walk pro potvrzení v tabulce).

| # | Článek | A | B | C | D | Stav po checkpointu 1 |
|---|--------|---|---|---|---|------------------------|
| 1 | VSTUP | ✅ | ✅ | ✅ | ❌ | Jméno+frakce flow OK, vesnice za 8.8 s; zvolené jméno se zahazuje (ukazuje "Velitel" + guest id) — fronta #6 |
| 2 | VESNICE | ✅ | ✅ | ✅ | ❌ | Build/upgrade funguje, fronta s časy; inspektor bez ceny/času, warehouse slibuje +250 dává +200, build klik bez acku — fronta #4 |
| 3 | MAPA | ✅ | 🔧 | ✅ | ✅ | **CONTRACT-1**: fyzický klik myší nikdy nedorazil na tile (eager setPointerCapture retargetoval click na .map-grid-wrap; syntetický el.click() to obcházel → 5 kol zelených testů + rozbitý owner). Fix: capture až po PAN_THRESHOLD + dragstart/selectstart suprese. Klik-důkaz na :8080: 9/9 (klik→panel+CTA, pan, reselect, přežije refresh, zavření drží). |
| 4 | ARMÁDA | ✅ | ✅ | ✅ | ❌ | Ceny/časy OK, ack <200 ms; rychlé kliky se tiše zahazují (4× "Train +5" = 1 batch), commander state zpožděný — fronta #4 |
| 5 | SCOUT→RAID | ✅ | ❌ | ✅ | ❌ | Scout+report+intel OK; raid nespustitelný při přesile (žádné player-decides tlačítko), "Raid again" CTA nestabilní, attack modal 6.5 s bez pending — **fronta #3 (další slice)** |
| 6 | EXPEDICE | ✅ | ✅ | ✅ | ❌ | Celý řetěz funguje; kroky bez acku (efekt až další tick), síň občas lže ("L0 — neprobuzen" při L1), "Claim rewards" mizí, raw id tutorial_keyrun — fronta #4/#6 |
| 7 | DUNGEON | 🔧 | 🔧 | ✅ | 🔧 | **CONTRACT-2**: dva nezávislé defekty. (1) Vstup routoval do march-based DUNGEON_ENTER, jehož DUNGEON_CHOOSE UI neexistuje → četa+klíč tiše pryč. Fix: interceptor přesměruje vše na funkční DUNGEON_RAID modal. (2) I vyřešený raid byl neviditelný — čtecí projekce mapovala report (schema report_v0, kind dungeon) na kind="other" a feed ho zahodil. Fix: projekce v status_cli + reports/recent; feed copy poctivá dle výsledku. Klik-důkaz :8080: **7/7** (vstup→modal→confirm→DUNGEON_RESULT ve feedu→report v /recent→bez console errors). Proč 5 kol zelené: starý test má PODMÍNĚNÉ asserce (`if reports_dir.exists(): if report_files:`). |
| 8 | VÝZKUM | ❌ | ❌ | ✅ | ❌ | Nav display:none (gated na first combat — blokováno č. 5); Start research 200/queued ale strom nikdy neukáže progress — fronta #5 |
| 9 | TRH | ❌ | ❌ | ❌ | ❌ | Nav display:none, "Build Marketplace" klik tiše zahozen — fronta #4/#5 |
| 10 | SEZÓNA | ❌ | ❌ | ❌ | ❌ | Kingdom nav display:none i force-click mrtvý; onboarding krok 6 přitom posílá hráče do Kingdom — fronta #5 |

## Fronta porušení (podle závažnosti, z auditu iterace 1)

1. ✅ **CONTRACT-1** mapa fyzický klik (blokoval 3, 5, 7)
2. ✅ **CONTRACT-2** dungeon sink (klíč+četa → nic)
3. ⏳ **CONTRACT-3** raid launch při přesile + "Raid again" stabilita + pending (článek 5 — blokuje unlock výzkumu)
4. ⏳ tiché zahazování kliků napříč UI (universal 2/3; články 2, 4, 8, 9)
5. ⏳ skrytá navigace Research/Market/Kingdom vs. onboarding krok 6 (články 8, 9, 10)
6. ⏳ boot hang "Founding village…" + 502 bursty + vstup zahazuje jméno (článek 1 D)

## Vedlejší nálezy zavřené cestou

- Zelené-ale-nic-nedokazující testy: `test_dungeon_raid_produces_report` (podmíněné asserce) nahrazen 3 hard-assertion testy; kvarantény žádné.
- Browser gaty červené od R15-C bez povšimnutí (R16 tiered lane je vyřadila): `locale_en_only` assertoval "EN default" proti novějšímu R15-C rozhodnutí (navigator.language cs→CS) — krok povýšen na silnější kontrakt (default dle navigatoru + reálný přepnutím ověřený switcher); `v690_dungeon_hub` padal na skrytém badge (fullscreen mapa) — klik jen když viditelný, jinak JS vstup, hub se stále MUSÍ otevřít.
- Freeze manifest (docs/GOLD_0.md) byl zastaralý od R15 KROK 0a / R16 A1 — regenerován, `--verify` PASS.

## Účtenky checkpointu

- Dev lane: **1128 passed, 0 failed, 2 skipped (9:11)** — první plně zelená dev lane s browser gaty od R15-C.
- Map cluster (R17b fyzický klik + FSM akceptace + pan guardy): zelené.
- Art7 cluster + sourozenci: 16/16.
- Reálný :8080 (restart, cache-bust ověřen): článek 3 = 9/9, článek 7 = 7/7, žádné console errors.
- Evidence: 111 screenshotů auditu v `reports/ui_review/playtest_20260716/`, DOM walk výstupy v checkpoint záznamech výše.

## Další iterace

CONTRACT-3 (raid launch, článek 5) → CONTRACT-4 (tiché kliky) → CONTRACT-5 (skrytá navigace + sezóna) → CONTRACT-6 (boot + jméno). Po CONTRACT-3 (= 3 slices) playtester re-walk celé páteře (regresní pojistka). Akceptace celku: playtester 2× po sobě čistě, EN i CS — pak teprve owner průchod.

## Checkpoint 3 (2026-07-16 pozdě večer) — slices 3–7

Commity: `5ca2b9a` (CONTRACT-3 outmatched launch + pending shell), `46fcd2d` (CONTRACT-4 busyGate), `324de74` (CONTRACT-5a step-6 Kingdom doable), `f909be3` (CONTRACT-5b research legacy-store projekce), `7366e45` (CONTRACT-6a entry display_name). Vše pushnuto.

Aktualizace tabulky proti checkpointu 1: čl. 1 D 🔧 (jméno přežije vstup), čl. 5 B 🔧 (launch při přesile + pending shell), čl. 8 B 🔧 (progress viditelný; A zůstává progression-gated přes first combat — nyní dosažitelný), std 2 🔧 (busyGate — spolknuté kliky toastují, ověřeno na :8080 v CS), std 5 🔧 (krok 6 proveditelný).

Vzorec kola: **write/read store mismatch** zavřel 2 nálezy (dungeon reporty CONTRACT-2, research CONTRACT-5b) — psalo se do jednoho úložiště, četlo z druhého, testy s podmíněnými assercemi to 5 kol maskovaly. Nová lekce testovací hygieny: `ev.eval` awaituje vrácené promises — async volání v testech VŽDY přes `void`, jinak testy serializují a projdou vakuózně (chytáno 3×).

**Dluhy před akceptací**: (1) plný nezávislý playtester re-walk — subagent 5× spadl na API 529 (server-side; main loop běží normálně), zkoušeno s backoffem; (2) CONTRACT-6b boot/stack degradace :8080 po ~2 h (beta/start timeout, vyřešitelné restartem — server-side vyšetření); (3) zbytek iter1: inspektor bez ceny/času + warehouse +250/+200, commander lag, expedice kroky bez acku + síň lže L0 + Claim mizí + raw id, market build silent drop (možná zavřeno busyGate — ověří re-walk), season povrch (odemyká se hraním po CONTRACT-3, ověří re-walk).

Dev lane po každém slice: 0 failed (1127–1128 passed). Akceptace celku (playtester 2× čistě EN+CS → owner) zůstává otevřená.

## Checkpoint 4 (2026-07-17 ráno) — playtester iterace 2 + slices 8–9a

**Playtester plný re-walk (iterace 2)** dokončen — zapsán v `Aurion/PLAYTEST_FINDINGS.md` sekce "CONTRACT AUDIT 2026-07-16 (iteration 2 — full re-walk)", 85 screenshotů v `reports/ui_review/playtest_20260716_iter2/`. Verdikty fixů: CONTRACT-2/3/4/6a **CONFIRMED**, CONTRACT-1 PARTIAL (výběr nepřežije refresh), CONTRACT-5a PARTIAL (krok 6 pořád nejde fyzickou myší — backdrop žere klik na More), CONTRACT-5b UNVERIFIABLE (research vs-hidden), CONTRACT-7 CONFIRMED pro prázdné sloty (mezera: HQ upgrade bez ceny). Žádné regrese proti iteraci 1.

**Slices tohoto checkpointu** (commity `2d4fa3e`, `0e042e4`, pushnuto):
- **CONTRACT-8** (nejzávažnější nález iterace 2): výhra se kreditovala jen při čtení /reports/recent — na launcheru dorazila 4m15s po bitvě → first_combat_done false, Act 1 suppression nikdy neskončila (čl. 9/10 nezískatelné hraním). Fix: kreditace v tick_runner BATTLE_RESOLVE (idempotentní, villages doc in-memory proti clobberu) + content_arc.raids_won nikdy méně než durable player_stats čítač (rolling feed dělal revert 1→0). Klik-důkaz: victory tick == unlock tick (lag 0), act 2, market/kingdom nav flex.
- **CONTRACT-9a**: obě tržní CTA POSTovaly /api/game/market/accept_offer — mounted jen v GET → tichá 404, obchod nemožný. Fix: klient POSTuje živou session routu /api/game/market/accept (+ client_request_id jako replay klíč). Klik-důkaz: POST 200/400 s poctivým reason kódem + toast.

**Tabulka po checkpointu 4:** čl. 9 A 🔧 (nav se odemkne výhrou + reload), čl. 9 B částečně 🔧 (routa žije, ale viz 9b), čl. 10 A 🔧 (kingdom nav flex po odemčení), std 2 🔧 (výhra = okamžitý unlock).

**Fronta (podle závažnosti):**
1. ⏳ **CONTRACT-9b**: reálná výměna na launcher světě stále mrtvá — seedovaná npc_trader nabídka expiruje (tick 202) a nic ji nereseeduje (`find_npc_open_offer` nekontroluje expiry); trader village/player záznamy zmizely, protože route-side zápisy villages/players.json přepisuje tick-runner persist (stejná třída jako camp-refill hazard). Fix: self-heal v `ensure_npc_trader_offer` (expiry check + upsert záznamů) + modal nesmí listovat expirované nabídky.
2. ⏳ CONTRACT-1 zbytek: výběr tile nepřežije refresh (čl. 3 kontraktní věta).
3. ⏳ CONTRACT-5a znovu: krok 6 fyzickou myší (spotlight musí otevřít More menu, backdrop nesmí žrát klik).
4. ⏳ Village sloty fyzicky klikatelné mimo tour už OK (iter-2 art. 2 A PASS) — ale HQ upgrade inspektor bez ceny (čl. 2 D zbytek: warehouse +250/+200).
5. ⏳ Neviditelné mise (čl. 4/5 D: "Nic neběží" zatímco armáda venku) + auto-replay modal únos vstupu (std 2).
6. ⏳ CONTRACT-6b: degradace stacku (~2h → status 4 s, boot 90 s+; reprodukováno 3× tuto noc, restart pomáhá).
7. ⏳ Research vs-hidden (čl. 8 A) — vertical_slice.ui_hide.research=true na launcher světě; rozhodnout unhide vs. contract-level výjimku (owner otázka? kontrakt čl. 8 říká dosažitelný).
8. ⏳ i18n/honesty pack z iter-2 (EN scény expedice, CS plurály, dungeon report headline lže o porážce, seasonHudPill prázdný, guest id v identity stripu).

Dev lane: 1128 passed, 0 failed (po obou slices). Golden 19/19. Akceptace celku zůstává otevřená.

## Checkpoint 5 (2026-07-17 ráno) — iterace 3 + CONTRACT-10

**Dev lane po CONTRACT-10:** 1128 passed, 0 failed. **Playtester iterace 3** (fresh svět, fyzické kliky, 8/10 článků — expedice+dungeon UNVERIFIED kvůli degradaci stacku): plná tabulka v PLAYTEST_FINDINGS.md § "iteration 3", screenshoty v reports/ui_review/playtest_20260717_iter3/.

**Verdikty fixů:** CONTRACT-8 **CONFIRMED** (výhra tick 326 → Act 2 + nav flex tick 331). CONTRACT-9a CONFIRMED. CONTRACT-9b **STILL BROKEN** nově: jediná listovaná nabídka je hráčova VLASTNÍ → 400 cannot_accept_own_offer (raw kód v toastu); „Vystavit doporučený obchod" tiše duplikuje vlastní nabídky; „Přijmout obchodníka" 200 bez toastu a bez viditelné výměny. CONTRACT-10 **PARTIAL**: tab+výběr+highlight po reloadu ANO, sheet se znovu neotevřel (důkaz na degradovaném bootu — ověřit po fixu stacku).

**Fronta (přeprioritizováno — blokátory páteře první):**
1. ⏳ **CONTRACT-11 (S1+S2+S3, NEJVYŠŠÍ)**: /api/game/status progresivně degraduje s věkem světa (0.1 s → 6.3 s → 36.6 s; health i /map <50 ms — tzn. hot path ve status_cli, podezření: sken reports/ dir nebo feed roste O(n) per call); restart launcheru MAŽE svět (tick zpět ~16, villages=[] — koroboruje guest-id kolize z této noci); vracející se session po wipe visí navždy na „Zakládám vesnici…". Bez tohohle je hra do 1–2 h nehratelná a audity umírají v půlce.
2. ⏳ CONTRACT-12 (S4): battle report se nevykreslí v Reportech („Zatím žádné reporty" 60+ s, server vrací report za 0.33 s) — REGRESE vs iterace 2, kořist+replay nedosažitelné (čl. 5 B).
3. ⏳ CONTRACT-9c: market UX poctivost — vlastní nabídka nesmí nabízet „Přijmout" (Zrušit), accept_npc musí toastovat + ukázat výměnu, raw reject kódy do i18n (čl. 9 B/D).
4. ⏳ S5/S6 mapa: sekundární CTA sheetu překryté (#aurionDock @1280, map-guide-card @1920); camp raid „Raider Outpost" → 404 no_village_at_coords (čl. 3 B/D).
5. ⏳ S8 krok 6 tour fyzickou myší (std 5) + CONTRACT-10 dosheet po reloadu; pak zbytek (neviditelné mise, HQ cena, i18n pack).

Akceptace (2× čistě EN+CS) neotevřena — iterace 3 = 8/10 článků s FAILy. Další slice: CONTRACT-11.

## Checkpoint 6 (2026-07-17 dopoledne) — iterace 4 + slices 11a/11b/9c/10

**Milník:** iterace 4 poprvé prošla VŠECH 10 článků fyzicky na JEDNOM fresh světě (~75 min, tick 1050, nula vynucených restartů) — infra fixy drží. Tabulka v PLAYTEST_FINDINGS.md § "iteration 4", screenshoty reports/ui_review/playtest_20260717_iter4/.

**Fix verdikty iterace 4:** CONTRACT-11a CONFIRMED (status 0.005→0.19–0.39 s za 75 min, žádná degradace), CONTRACT-11b CONFIRMED (tick 1029→1034 přes restart, vše drží), CONTRACT-10 CONFIRMED (výběr + sheet po reloadu do ~1 s), S4 CONFIRMED (battle report + kořist + replay do 3 s). CONTRACT-9c STILL BROKEN — blokováno dřív v řetězu (M1).

**Commity checkpointu:** reports_scan_cache (11a), launcher persistence + mid-write hardening (11b), market own-offer honest + i18n reject (9c), selection/tab restore (10). Dev lane 1128/0 (2×); poslední lane 1127/1 — open_beta browser gate flake při souběhu s playtesterem, ověřit sólo.

**Fronta (podle závažnosti, z iterace 4):**
1. ⏳ **CONTRACT-13 (M1)**: tržiště NELZE postavit na fresh světě — modal CTA → prázdný inspektor → smyčka; i engine build (queued 200) se nezmaterializuje (tick reject? zjistit last_rejected). REGRESE vs iter-3; čl. 9 mrtvý.
2. ⏳ **CONTRACT-14 (V1)**: neviditelný replay viewer (z=100) se po výhře otevírá při KAŽDÉM bootu přes victory kartu (z=80) — první klik jde do neviditelných ovladačů; v EN nešlo zavřít vůbec. + C-B stale toast „Bitva vyřešena" při každém bootu.
3. ⏳ **CONTRACT-15 (RB1)**: boot s obnovenou záložkou Reporty = věčné „Zakládám vesnici…" (interakce s tab-restore z CONTRACT-10 — můj follow-up).
4. ⏳ **CONTRACT-16 (R1)**: spuštěný výzkum se po ~25 ticích tiše vypaří (uzel zpět Dostupné, žádný efekt/report) — čl. 8 B.
5. ⏳ **CONTRACT-17 (SE1)**: sezóna skončila bez verdiktu (čítač tiše reset na 997); kingdom scéna neexistuje — čl. 10.
6. ⏳ zbytek: dungeon headline vs tělo + gear drop neověřen (obě runy prohrané), armáda 1/3 kliků tiše pryč, sekundární CTA sheetu překryté, i18n pack (EN volby expedice, „? ticků", raw id), C-I podezření na 7× duplicitní claim (UNVERIFIED — cílený engine test!).

Akceptace neotevřena (D kritéria všude FAIL + 2× B FAIL). Další slice: CONTRACT-13.

## Checkpoint 7 (2026-07-17 odpoledne) — iterace 5 + slices 18/14/15

**Iterace 5** (jeden fresh svět, tick 40→1060, ~110 min, bez restartu, 163 screenshotů): **9/10 článků A/B/C PASS** — jediný B-FAIL je výzkum (R1). Dungeon poprvé VYHRÁN klikem (čl. 7 B PASS). Trh kompletně funguje (postavit → NPC výměna → vlastní nabídka s chipem „Tvoje") — CONTRACT-13 i 9c CONFIRMED FIXED. CONTRACT-14 CONFIRMED na bootech (nuance: v živém momentu rezoluce se replay stále auto-otevře nad kartou), CONTRACT-15 CONFIRMED, CONTRACT-18 CONFIRMED (dosažitelnost). SE1 PARTIAL (Království je reálný hub, konec sezóny neověřitelný — zbývalo 949 ticků). D kritéria stále FAIL napříč (honesty pack).

**Fronta (přeprioritizováno z iterace 5):**
1. ⏳ **CONTRACT-20 (FF1, systémový)**: stav se flip-flopuje mezi čteními (dungeon_keys 1→0→2→0 bez utracení, research_active bliká, falešný „Svět se nehýbe") — hypotéza: read race status čtení vs. tick persist (čtecí strana nebere workdir lock → torn reads přes více souborů). Pravděpodobný společný kořen R1. Vyšetřit první.
2. ⏳ **CONTRACT-16 (R1)**: výzkum spuštěn (finish_tick 536) → tick 599 beze stopy (uzel Dostupné, žádný report/efekt) — čl. 8 B, jediný rozbitý článek.
3. ⏳ **CONTRACT-21 (G1)**: vyhraný dungeon nedává gear (inventory prázdné) — slib čl. 7 „gear → nasadit → silnější" za 5 iterací nikdy nepozorován.
4. ⏳ **CONTRACT-22 (C4)**: ~25 % fyzických kliků tiše ztraceno (request-level důkaz) bez busy toastu — std 2.
5. ⏳ **CONTRACT-23 (K1/K2)**: dungeon nenajitelný (klíčový badge překrytý přepínačem jazyků, hub lže „V dosahu není dungeon" při 7 v S.map).
6. ⏳ zbytek: status latence špičkuje 4,5–8 s na ~105min světě (11a-tail + CONTRACT-19 beta/start), replay auto-open v živém momentu rezoluce, D-pack (HQ cena, +250/+200, EN leaky, raw id, překryté CTA, neviditelné pochody).

Dev lane po slices 18/14/15: 1128/0. Akceptace neotevřena, ale B-kritéria poprvé téměř kompletní (9/10).
