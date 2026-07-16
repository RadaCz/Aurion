# AURION HUB — master note

> Jeden vstupní bod pro člověka i agenty. Agent: přečti tenhle soubor a projdi odkazy — pak znáš celý projekt. Radek: tohle je tvůj rozcestník v Obsidianu.

## Aktuální stav (čti první)

- [Poslední stav loopu](Aurion/.agents/fable/LOOP-STATE.md) — co je hotové, co běží, co dál (agenti aktualizují po každém commitu)
- [Aktuální /goal k vložení](GOAL_NIGHT_A1.md) — trvalý spouštěč pro Claude Code
- Poslední report kola: `Aurion/.agents/fable/FINAL_REPORT_R11_AUDIT.md` (a starší FINAL_REPORT_5–11)
- [Session log](Aurion/.agents/fable/STATE.md) — deník po sessions

## Pravda o produktu

- [STATUS](Aurion/docs/STATUS.md) — verdikt po oblastech, verze
- [PRODUCT_TRUTH](Aurion/docs/product/PRODUCT_TRUTH.md) — co je a co není scope
- [Uzavřená rozhodnutí](Aurion/.agents/fable/DECISIONS.md) — authority mapy, cuts, reversibilní flipy
- [Master plán](Aurion/.agents/fable/MASTER_PLAN.md) — brány A1→A4, Studio, ops
- [Druhý mozek — INDEX](../../brain/wiki/INDEX.md) — kurátorská wiki celé historie projektu (read-only kontext; při opakovaném problému hledej „DO NOT RETRY" ve forensic-record)

## Jak se tu pracuje (pro agenty závazné)

- [CLAUDE.md](CLAUDE.md) — role, pravidla, named mistakes
- [OPERATOR_MANUAL](OPERATOR_MANUAL.md) — jak myslet: verifikace, riziko, self-attack
- Pravidla, co musí přežít: důkaz jen klikem (UI), mrtvá CTA = bug, „tester-ready" říká jen owner, LOOP-STATE po každém commitu, VŽDY verifikovat vlastní práci

## Subagenti (fleet)

- `.claude/agents/playtester.md` — hraje hru harnessem jako nový hráč, jen hlásí nálezy do `PLAYTEST_FINDINGS.md` (nikdy needituje kód)
- `.claude/agents/verifier.md` — nezávisle ověřuje tvrzení makera (commity, testy, evidence, stav); maker nikdy nesoudí sám sebe
- Orchestrátor (hlavní CC session) je volá automaticky podle popisu, nebo na výzvu: „use the playtester subagent"

## Hra a Studio

- Spuštění: `AURION.cmd play` → 127.0.0.1:8080 (nav: Home / Game / Studio)
- Galerie before/after: `Aurion/reports/ui_review/` (po každém UI slicu)
- UI směry (zamítnuté, keep current): `Aurion/reports/ui_direction/index.html`
- [Studio LIVE za 10 minut](Aurion/docs/ops/STUDIO_LIVE_IN_10_MIN.md) — jediné owner kroky ke skutečným objednávkám
- Tester packet: `Aurion/out/aurion_tester_packet_*.zip` + [průvodce playtestem](Aurion/docs/10_MIN_PLAYTEST.md)

## Známé díry (hlídané)

- `.agents/fable/` je gitignored → BEZ ZÁLOHY a Obsidian ji nevidí (tečková složka) → řeší mirror slice (viz níže)
- 2 xfail bugy z R11 auditu: útok-bez-scoutu nedosažitelný klikem (Bug A), attack-confirm nefrontí pochod (Bug B)

## Deník

Agenti: po každém kole připiš řádek — datum · kolo · commity · jedna věta. A pusť `python -m tools.notes_mirror_v1` (zrcadlo `.agents/fable/` → `Aurion/notes/agents/`, aby zápisky z toho kola padly do gitu).

- 2026-07-14 · R5 · 589b3e9…cc41cb8 · 3 ze 11 ownerových UI bugů zavřeno, zbylých 8 zablokovaných výpadkem Browser pane infra.
- 2026-07-14 · R6 · d5c3af1…19966e8 · Playwright harness `tools/ui_evidence_v1.py` postaven (odblokoval R5), P0-UI + P1-2 + P1-3 + P1-8 + P1-9 + i18n guard shipped.
- 2026-07-14 · R7 · 2b0aa38…05f76cd · P1-4/5/6 shipped, per-test ephemeral `game_api_server` fixture přepsán, stabilita #5 = 0 failed × 2 běhy.
- 2026-07-14 · R8 · 7239b04…dbd082d · P1-7 scaffold, POI threat/opportunity pulses, unit silhouettes militia+archer+scout.
- 2026-07-14 · R9 · 6dbe7f2…4a00d51 · P1-7 last-mile end-to-end + expedition click proof + village art + P2 deep modal sweep, verdikt 1 failed (dokumentováno).
- 2026-07-14 · R10 · d8d520c…7223d99 · Outmatched banner s čísly, art SVG unify (terén+vesnice), expedition full chain (API), 3 flaky testy serializovány pod heavy_io, fresh-guest + post-onboard audity.
- 2026-07-15 · R11 + audit · c67af4a…d499b1f · 9 ownerových bugů zavřeno, CORS díra v harness odhalena, 2 nové xfail bugy nalezeny auditem.
- 2026-07-15 · R11-post notes-mirror · 9d08ec6 · `tools/notes_mirror_v1.py` + `Aurion/notes/agents/` git-tracked mirror `.agents/fable/`, HUB deník backfill R5→R11, standing rule přidáno do LOOP-STATE.
- 2026-07-15 · R12 Blok A · 7bd0fc7 · Oba xfail bugy z auditu opraveny — confirm-handler homeTroopCount fallback (Bug B) + blind-attack CTA na unscouted tilu (Bug A); cluster 18 passed / 1 xfailed (jen R11-2).
- 2026-07-15 · R12 A/B/C1+C4/D2+D3+D4 · 7bd0fc7…2b3ec0e · Blok A xfails→pass, pending-ack pattern (<200ms), tick eta labely, ?fresh=1 reset, packet freshness, R11-2 residual closed; C2/C3/D1 spawned jako fokusované follow-upy.
- 2026-07-15 · R12-D1 chapter1 overlay · (this commit) · Konec 20min oblouku — po prvním DUNGEON_RESULT/Victory se otevře modal „Kapitola 1 hotová" + 3 textarey + Odeslat (mailto Radek) + Napsat později; localStorage flag, single-fire per guest; 2 click-testy zelené.
- 2026-07-15 · R13 · b9b1b82…2c8665c · Vnímaná latence: interpolace surovin mezi ticky (R13-A + FIX z playtestera), tick-aligned poll scheduler + eager pollSchedulerNow (R13-B + FIX z playtestera), wrapPendingAck rolled out na 5 akčních tlačítek v 5 commitech (R13-C1–C5), packet cleanup + F4 mailto EN-SSOT (R13-D). Nový fleet ritual: playtester subagent po každém bloku + verifier před FINAL_REPORT (maker nikdy nesoudí sám sebe).
- 2026-07-15 · R14 · 4a790dd…5f9b15f · Pravda v UI: onboarding tour advances all 6 steps (R14-A, real bug fix), F5 dungeon-key badge always reachable + F1 verify + A3 candidate table (R14-B, brain-memory sourced), meta-gate + map_pan_live flakes precise-cause diagnosed and fixed (R14-C), strict-cap guards on R13 numeric contracts (R14-D). **Full pytest -n auto = 0 failed** (4045 passed, 5 skipped, 660s) — first 0-failed full run since R10-4. Nové standing pravidlo: hledat brain/raw forensic paměť před opakováním opravy.
- 2026-07-16 · R15 · 469dfac…d1874f0 · Konsoliduje 2 ownerovy playtesty 15./16.7.: per-boot cache-bust token (KROK 0a — root cause "green tests, broken for owner" 3× recurring), aged-world fixture (KROK 0b/0c), slot contract bez route-stealu (BLOK A), expedition silent-fail surfacing s human_hint (BLOK B), `?fresh=1` clears entry_done + navigator.language locale (BLOK C), village vizuální kontrakt bez ghost silhouettes/floating labels (BLOK D), raw-ID sweep market+#meV+leaderboard (BLOK E). Full pytest 34 failed (všechny pre-existing parallel-load flakes; R15 samo shipped čisté, verifier SHIP po opravě CONTRADICTED). R16 opener: map-tile flake cluster + BLOK D rules 2/3/5 design pass.
- 2026-07-16 · R16 · 61e56ff…cda97a5 · Fáze 0+1 z TECH_DEBT stabilizace verdiktu + village visual rules 2/3/5 + architectural review. OPENER real launcher walk (AURION_PLAY.cmd :8080) chytil 2 real bugs (interior-art-ghost v lab preview + local_reverse_proxy_v1 nedělal cache-bust). BLOK A: quarantine marker (asserce se nikdy nezměkčují, R15 skip-tolerance vrácena), pre-commit manifest hook (4. recidiva zavřená), test tiering (dev/ui-harness/full), gate cap 54, první aggregator quarantine (opus_4_8). BLOK B: single next-slot highlight + tooltip max 1 + 1280×800 no-clip. BLOK C: `docs/ARCHITECTURE_REVIEW_2026_07.md` READ-ONLY strategic audit (monoliths verdict, aurion_web/js map, test architecture, gear/combat A3), scored proposals. Full-lane pytest **24 failed 4032 passed 19:48** (z R15 34/32:14 → -10 selhání, -12 min). 22 zbývajících = pre-existing map-render + meta-aggregator flakes; R16-caused 2 uzavřeny post-verdict.
- 2026-07-16 · CONTRACT checkpoint 1 · ea2dd93…879d001 · Kontraktový režim (autorita GAME_CONTRACT.md): playtester audit páteře 1→10 na reálném :8080 (tabulka v FINAL_REPORT_CONTRACT.md, 111 screenshotů). **CONTRACT-1**: fyzický klik myší na tile NIKDY nedorazil — eager setPointerCapture retargetoval click na .map-grid-wrap; syntetický el.click() to obcházel → proto 5 kol „zelené testy, rozbitý owner". Fix: capture až po pan prahu; klik-důkaz 9/9. **CONTRACT-2**: dungeon sink (klíč+četa→nic) = 2 defekty: vstup routoval do march-based DUNGEON_ENTER bez choose UI + čtecí projekce zahazovala dungeon reporty (kind="other"). Fix: interceptor→DUNGEON_RAID modal + projekce ve status_cli/reports_route; klik-důkaz 7/7. Starý „produces_report" test měl podmíněné asserce — nahrazen 3 hard testy. Gaty locale_en_only+v690_dungeon_hub červené od R15-C bez povšimnutí — srovnány s novějším rozhodnutím (silnější checky). **Dev lane 1128 passed 0 failed** — první plná zelená s browser gaty od R15-C. Fronta: raid launch → tiché kliky → skrytá nav → boot+jméno.
- 2026-07-16 · CONTRACT checkpoint 2 · 5ca2b9a…(this) · **CONTRACT-3**: outmatched attack modal měl místo launch tlačítka jen tab-switch na Train — confirm teď VŽDY launchuje („Launch raid anyway") + sekundární „Train army first"; pending shell renderuje okamžitě (bylo ~6.5 s mrtvého vzduchu). **CONTRACT-4**: ~15 handlerů tiše zahazovalo kliky přes `if(S.busy) return;` — busyGate() s throttled toastem (en+cs), sweep 14 souborů. Iterace 2 spot-check na :8080: všechny 4 opravy CONFIRMED FIXED klikem, CS čistá; playtester subagent 4× spadl na API 529 → plný nezávislý re-walk DLUŽEN před akceptací. Lekce: 3 drafty testů prošly vakuózně (ev.eval awaituje async → `void`; success toast ≠ drop feedback) — zapsáno v LOOP-STATE. Nový nález: :8080 stack po ~2 h degraduje (beta/start timeout) → CONTRACT-6. Fronta: 5 skrytá nav → 6 boot+jméno.
- 2026-07-16 · R17 · 7592c1a · Map selection FSM (`aurion_web/js/map_selection_fsm_v1.js`) — nahrazuje `S._selClosed` boolean-flag coupling explicitním state machine IDLE→SHEET_OPEN. Owner nahlásil ten samý bug 5× (R5/R11/R15/R16/dnes): klik na tile, sheet zmizí nebo CTA nejde poslat. Root cause byl architekturální: 5 pieces implicit state mutované 3 soubory + ~6s renderMap wipe of #view.innerHTML. `world.js::selectTile` + auto-reopen block delegují na FSM; `game_modal.js::closeMapBottomSheet` volá `MapSelectionFSM.close()`. **Acceptance suite 5/5 green v 79s** — pokrývá select, renderMap wipe survival (rekurentní bug), reselect, close+no-auto-reopen. Real 8080 5-step DOM walk zeleně. Nová pravidla: owner-reported bugy NIKDY do karantény; map testy MUSÍ v verdiktu. Un-quarantined R15-B; R11-0 + P1-4 guardy migrované na aged_world. Full-lane pytest **21 failed 4035 passed 18:34** (z R16 24/19:48 → -3 selhání, 0 R17-caused). **ČEKÁM NA OWNERA — R17 se nezavírá dokud Radek osobně nepotvrdí v prohlížeči.**
