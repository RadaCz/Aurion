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
