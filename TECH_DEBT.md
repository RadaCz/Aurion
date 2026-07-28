# AURION — Tech Debt Audit (2026-07-16)

> Perspektiva: core + Studio ZAMČENÉ; hra = každá shipnutá mechanika použitelná klikajícím hráčem. Priorita = (Dopad + Riziko) × (6 − Pracnost). Čísla změřená dnes: tick_runner **14 942** ř. (bylo ~13,7k — roste i přes PRODUCT_LOCK), service **13 784** ř., 60 JS souborů / 14,9k ř., **1 349** test souborů, **54** gate tools (před 3 dny 45 — pyramida se dál množí), 329 tools, **103** Chromium/harness testů, full suite **32 min** (v R14 11 min).

## Prioritizovaný seznam

| # | Dluh | Kategorie | Dopad | Riziko | Prac. | Priorita | Co s tím |
|---|------|-----------|-------|--------|-------|----------|----------|
| 1 | **„Skip-tolerant" změkčování asercí** — R15 přidal toleranci do tile-modal testu, aby prošel; to je přesně cesta zpět k falešné zelené | test | 3 | 5 | 2 | **32** | ZÁKAZ pravidlem: flaky test → karanténní lane (oddělený marker, neběží v verdiktu, má issue s příčinou), nikdy oslabení asserce. 1 slice. |
| 2 | **Meta-gate aggregator pyramida** — každá změna UI kontraktu rozbije 5+ aggregátorů (closed_alpha, opus, unified_product, playable_beta, export_proof…), které přehrávají celé journey a assertují staré tvary; 48→34 failed v R15 je z 80 % tohle | test/arch | 5 | 4 | 3 | **27** | Cíl: JEDEN kanonický journey gate + leaf testy. Aggregátory ztenčit/vyřadit po jednom SPRAWL procesem (grep důkaz, vlastní slice). Zmrazit vznik nových gate tools (54 a dost). |
| 3 | **Rozptýlené UI kontrakty v testech** — chování (slot klik, tile modal, sprites) assertuje N souborů; záměrná změna = kaskáda | test | 4 | 4 | 3 | **24** | Centrální contract helpery/fixtures (`tests/_helpers/ui_contracts.py`); testy čtou jeden zdroj pravdy; migrovat průběžně při každém dotyku, ne big-bang. |
| 4 | **Runtime full suite 11→32 min za jedno kolo** — 103 Chromium testů + aged fixtures + serializace; smyčka zpětné vazby se dusí | test/infra | 4 | 3 | 3 | **21** | Tiering: dev lane (min) / UI lane (hodiny, nightly) / full (před release). Sdílet browser context v xdist skupině, aged fixture cache-ovat na session. Cíl ≤ 15 min full. |
| 5 | **Manifest regen se zapomíná** (4. výskyt) | proces | 2 | 2 | 1 | **20** | Git pre-commit hook / do slice-commit skriptu: automaticky `tools.tests_manifest` když se mění `tests/*.py`. 1 slice, konec třídy chyb. |
| 6 | **Legacy twins v gate cestách** (web_ui, telegram) — udržují se jen kvůli gate assertům, hráč je nikdy nevidí | arch | 2 | 3 | 2 | **20** | Vyřadit z aggregátorů (souvisí s #2); twins zmrazit úplně (žádné testy parity v verdiktu). |
| 7 | **tools/ sprawl** — 329 souborů, 54 gates, RUN_* cmd | code | 3 | 2 | 2 | **20** | Pokračovat SPRAWL_CLEANUP procesem po jednom; nikdy mass-delete. Napojit na #2. |
| 8 | **Růst monolitů navzdory LOCKu** — tick_runner +~1,2k ř. za 3 dny (dispatch hooky bobtnají) | code | 3 | 3 | 4 | **12** | Guard test na počet řádků (strop + budget na hook); nové handlery DŮSLEDNĚ do modulů. Bez refaktoru — jen zastavit růst. |
| 9 | **Dvojí gear/inventory povrch + 3 combat cesty** (heroes.json vs inventory.json; battle/raids/dungeon_raid) | arch | 3 | 4 | 4 | **14** | Až s A3 (D2/D3 vlnou), s authority mapou předem. Teď jen nezvětšovat. |
| 10 | **State/doc sprawl** — 7 FINAL_REPORTů, LOOP-STATE, STATE, HUB, mirror, brain: redundance roste | doc | 2 | 2 | 2 | **16** | FINAL_REPORT_N sloučit do jednoho `ROUNDS.md` (append-only) při dalším kole; LOOP-STATE zůstává jediný „kde jsme". |
| 11 | **Windows/prostředí křehkost** — WinError 5, porty, browser pane, mount artefakty | infra | 3 | 3 | 4 | **12** | Zdokumentované workaroundy stačí (AURION.cmd stop, retry vzory); neinvestovat víc, dokud nebolí verdikt. |

## Co NENÍ dluh (a nesahat na to)
- Monolity samotné (LOCK + dispatch funguje; přepis = měsíce rizika bez hráčské hodnoty).
- Determinismus/golden aparát — to je příkop, ne zátěž.
- Behavior testy hry (crown jewels).
- Vanilla JS bez frameworku — framework migrace by byla čistá ztráta.

## Fázový plán (vedle produktové práce, ne místo ní)
- **Fáze 0 (teď, ~1 den):** #1 karanténní pravidlo + #5 manifest hook + rozhodnutí o tieringu (#4). Zastaví krvácení důvěry ve verdikt.
- **Fáze 1 (1–2 kola, prokládané s produktem):** #2 ztenčení aggregátorů + #6 twins ven z verdiktu → full suite zpět ≤15 min, verdikt = leaf testy + 1 journey gate.
- **Fáze 2 (průběžně):** #3 contract helpery při každém dotyku testu; #8 line-budget guard.
- **Fáze 3 (s A3):** #9 authority mapy + konsolidace gear/combat povrchů.
- **Nikdy:** přepis monolitů, mass-delete tools, migrace frameworku, „velký úklid" jako samostatný projekt.

## Poznámka k dnešním 34 failed
~80 % = třída #2/#3 (aggregátory + rozptýlené kontrakty po záměrných R15 změnách), zbytek flaky Chromium (#1 třída) + manifest (#5). Není to 34 nezávislých požárů — jsou to 3 strukturální příčiny z tabulky. Po Fázi 0+1 by stejná změna kontraktu rozbila ~3 testy, ne 48.
