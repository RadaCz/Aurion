# Fun roadmap — jak z „funguje" udělat „baví"

_Vytvořeno 2026-06-29. Zakotveno v reálném kódu (play.html, js/, game/content/balance_first_hour_v1.json). Cíl: pěkná, hratelná, zábavná hra. Prioritizováno P0→P2._

## Severní hvězda

Hru **nikdo reálně nehrál** (0 hráčů, 0 retention dat — viz KNOWN_ISSUES). Žádná z níže uvedených úprav nenahradí **5 kamarádů na 15 min**. Packet je hotový (`reports/playtests/HUMAN_PLAYTEST_15MIN_V669.md`), čeká na testery. **To je P0 nad vším ostatním.** Kód níže zvyšuje šanci, že po 15 min budou chtít hrát dál.

---

## P0 — První hodina musí chytit

### 1. Time-to-first-fight je příliš dlouhý
`game/content/balance_first_hour_v1.json`: první stavba tick 3, první trénink **tick 34**, první boj **tick 62**. Raná hra je čistě ekonomická (záměr), ale nový hráč potřebuje „výhru" / dramatický moment v prvních ~5 minutách, jinak odpadne.
- **Fix A (levný):** zařadit malý combat/loot moment dřív (slabý NPC tábor dosažitelný s ~3 militia kolem tick ~20), nebo skriptovaný „přepadený jsi" mini-event s jistou výhrou.
- **Fix B:** ekonomickou fázi „ozábavnit" (viz P1 juice), aby čekání na boj nebylo nuda.
- ⚠️ Změna čísel se dotkne balance-contract testů — měň balanc a test společně.

### 2. Jeden kanonický „co dělat dál", ne pět
`aurion_web/play.html` má **hřbitov** staré guidance UI v `.legacy-strips` (display:none): `coach`, `flowRail`, `situationPanel`, `retentionStrip`, `socialStrip`, `actBadge`, `midgameStrip`, `seasonStrip`, `govStrip`, `first10MinPlan`, `nextStepPanel`. Vedle nich běží **aktivně**: `taskmasterDock`, `next_action_chip.js`, `first_day_checklist.js`, `onboard_banner.js`, `coach.js`.
- **Problém:** příliš mnoho soupeřících systémů „co teď" → nekonzistentní vedení, těžká údržba, vizuální šum.
- **Fix:** vybrat JEDEN kanonický (doporučuji `next_action_chip` + `first_day_checklist` pro early game), zbytek smazat (JS modul + DOM hook + jeho test) jako vertikály. Zmenší, jasnější UI.

### 3. Skrýt nedodělané systémy
KNOWN_ISSUES: ~15 systémů (alliance, season, dungeon, kingdom, expedition, rally, research, market…) je „wired, ne dodělané". V `play.html` jsou hub moduly načítané (`alliance_hub`, `season_hub`, `dungeon_hub`, `kingdom_hub`, `expedition_arc`, `rally_hub`, `research`, `market`).
- **Fix:** feature-flag — v early/alpha ukázat jen **core loop** (village/map/army/reports + quests). Půldodělané huby skrýt za flag, dokud nejsou dobré. Lepší 4 leštěné taby než 11 polorozbitých.

---

## P1 — Game feel (malá práce, velký skok)

Existuje `js/juice.js` + `js/village_juice.js`. Audit: má **každá** klíčová akce uspokojivý feedback?

| Akce | Mělo by mít |
|---|---|
| Resource tick | čísla v HUD „cvaknou" / odpočítávají, ne skok |
| Build complete | pop + zvuk + budova se „posadí" do mapy |
| Train complete | jednotky „naběhnou", badge pulzne |
| Raid win/loss | velký dramatický moment (overlay už je: `#victoryMoment`) |
| Reward claim | konfety/záblesk + číslo +X vyletí |
| Level up budovy | jasná vizuální změna ikony |

- **Fix:** projít `juice.js`, doplnit chybějící hooky. `#victoryMoment` overlay už existuje — využít ho i pro menší výhry. Současný `juice.js` pokrývá jen resource-pulse + build-flash + key-fly; chybí train-complete, reward-claim, level-up.
- **Zvuk je VYPNUTÝ záměrně a hlídají to testy.** `playSfx(){ /* disabled — no audio */ }` (juice.js i shell.js). `tests/test_ui_kingdoms_v1.py::test_sfx_disabled` zakazuje `AudioContext` v juice/shell; `test_play_html_player_experience_contract_v1.py` vyžaduje marker „disabled — no audio". Call-sites existují: `playSfx("march"|"loot"|"battle"|"build")`.
  - **Produktové rozhodnutí pro majitele:** chceme SFX zpět? Pokud ano → lehká WebAudio vrstva (syntetické tóny, bez asset souborů) + mute toggle + lazy AudioContext na první gesto, A SOUČASNĚ upravit/odebrat ty dva guard testy. Doporučuju zapnout — zvuk je největší levný násobič „pocitu" — ale ověřit poslechem (proto ne naslepo).

## P1 — Mobil
KNOWN_ISSUES: „desktop-first, mobil funkční ale neleštěný". `play.html` má viewport meta s `maximum-scale=1`. Pokud cílíš na P2E/širší publikum, mobil rozhoduje. Audit `play-travian-ui.css` na malých šířkách.

---

## P2 — Po prvním reálném playtestu

- Střední/late hra (po prvním boji) — proč hrát dál? Sezóny, leaderboard, aliance — ale až budou dobré.
- DAO / P2E — **až bude hra prokazatelně zábavná.** Token bez fun = mrtvý token.

---

## Doporučené pořadí práce

1. **Sežeň 5 testerů** (paralelně se vším). Bez dat hádáme.
2. **P0.2** (jeden guide) + **P0.3** (skrýt nedodělky) → čistší, jasnější UI hned.
3. **P1 juice** audit → okamžitý skok v „pocitu".
4. **P0.1** (dřívější boj) → po playtestu, dle reálné nudy.
5. Mobil, pak střední hra.

Souvisí s úklidem: [SPRAWL_CLEANUP.md](SPRAWL_CLEANUP.md) (UI guidance hřbitov = stejný vzor sprawl jako gate web).
