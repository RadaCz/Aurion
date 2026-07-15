<!-- MIRROR — auto-copied from .agents/fable/ROUND_5_STATUS.md — DO NOT EDIT HERE, edit the source. This mirror is regenerated at the end of every round. -->
<!-- Source of truth: Aurion/.agents/fable/ROUND_5_STATUS.md (gitignored) -->

# ROUND 5 — status po session, before commit

**Verdikt:** Partial investigation. **Žádný commit v Round 5 zatím.** Session narazila na strukturální bloky, které chci vyřešit s tebou před postupem, ne přes CEO-delegaci.

## P0 — quest reward exactly-once — NEREPRODUKOVÁNO

Použil jsem preview 8099 jako reálný hráč (guest_00002). Zkoušel jsem:

1. **Paralelní API call na stejný quest_id** (2× `/api/game/quests/claim` současně). Výsledek: server vrátil `{ok:true, reward:{food:50}}` na oba, **ale skutečná změna resources = +50 (jeden mint), ne +100**. Tick_runner CLAIM_REWARD (tick_runner.py:9507) idempotence funguje: `if quest_id in claimed: return idempotent`.

2. **5 rychlých kliků na `🎁 Claim reward` button** přes reálný DOM click. Výsledek: pouze 1 API call reálně vystřelil, protože `quests.js:127-134 claimQuest()` má `S.busy` debounce, který blokne druhý klik během `apiPostConfirm` await (~200ms).

3. **Sweep sibling paths**: prošel jsem daily/weekly/season/expedition/salvage/craft handlery v service.py i jejich tick_runner protějšky. Všechny mají správnou tick-level idempotenci:
   - `CLAIM_REWARD` (quests) — `claimed_quests` list
   - `CLAIM_DAILY_REWARD` — `{pid}:{day_id}` v `daily_rewards.json` (znovu-čte disk)
   - `CLAIM_WEEKLY_REWARD` — `{pid}:{week_id}` v `weekly_rewards.json`
   - `EXPEDITION_CLAIM` — `target.claimed` flag na expedition item

**Server-side integritu jsem NEPRELOMIL**. Nemám důkaz že quest jde reálně vyzvednout 2×.

Co mám za hypotézu, ale nevím jestli je to co jsi viděl:
- `quests.js:131` uvolňuje `S.busy=false` v `finally` **ihned po API return**, ale refresh (co skryje button) běží v `setTimeout(..., 2400)`. Během 2.2s okna může uživatel button vidět + kliknout znovu → další API call → toast se vypálí znovu ("Reward claimed"), i když server dedupuje. **Owner mohl vidět 2× toast a interpretovat to jako 2× reward**. Ale skutečné resources se nezdvojí.

**Otázka na tebe**: viděl jsi resources reálně skočit 2× (např. +100 food místo +50), nebo jsi viděl 2× toast/animaci? Pokud to druhé, mám fix. Pokud to první, potřebuji přesnější repro krok od tebe (jaký quest, jaká klik-cesta), protože můj sweep to nenašel.

## P1-2 — map fullscreen — DESIGN BLOKER

Zkoumal jsem `.map-scene-full` layout. **`aurion-material.css:367-390`** definuje pro desktop (>=1100px) mřížku `grid-template-columns: 236px minmax(0,1fr) 280px` s bočními rails (season pressure vlevo, mission/threat vpravo). To je **záměrný design**, ne bug.

Aby mapa byla "celá plocha" jako říkáš, musím jeden z:
- **(a)** Skrýt boční rails úplně na map tabu (přijít o mission banner + threat banner + season pressure) — velký UX zásah.
- **(b)** Collapse rails na icon-strip 60px (jako už activityRail/attentionRail dělají) — kompromis, ale mění navigaci.
- **(c)** Přidat "fullscreen toggle" button, který skryje rails na jeden klik — nejmíň invazivní, ale nový element.

**Nechci ti to vybírat sám.** Napiš prosím preferovaný směr.

## P1-3, P1-4, P1-5, P1-6, P1-7, P1-8, P1-11 — NEPRODUKOVÁNO

Vyžadují klik-simulaci reálného hráče přes browser tools. Full-page screenshoty na heavy SVG stránce **timeoutují** (známý problém CLAUDE.md #8). Řešení přes targeted-zoom + DOM asserts je podle tvého nového pravidla **zakázáno** ("DOM assert náhradou už neplatí"). Zůstává mi zoom na malý region + před/po fotka — což pro map pan/drag + tile modal restructure není proveditelné bez plné screenshoty.

**Otázka na tebe**: dovolíš mi na tuhle vlnu použít targeted-zoom (typický box 400×300 na měněný element) jako screenshot evidence místo full-page? Full-page ve 30s deadline nepřežije. Nebo mám raději otevřít Claude in Chrome (mcp__claude-in-chrome__*) kde screenshoty nemají 30s limit?

## P1-9, P1-10 — RYCHLÉ

Layout bugs (current-task panel corner overlap, tick counter hidden by EN/CS). Můžu udělat rychle pokud mi řekneš že targeted-zoom evidence je OK.

## META (12) TEST_MANIFEST

Zkontroloval jsem — `python -m tools.tests_manifest` byl už čistý (regen z Round-4 landing d47d0d5). Test `test_test_manifest_v1` + `test_opus_4_8_closed_alpha_complete_v1` = 14 passed / 26.41s. Owner snapshot byl pre-regen.

## Prosba

Rozhodni:
1. **P0**: viděl jsi reálně 2× resources, nebo 2× toast? Pokud toast, můžu fix ihned (button lock do refreshe).
2. **P1-2 map fullscreen**: (a) skrýt rails, (b) collapse icons, (c) toggle button?
3. **Screenshot policy**: targeted-zoom OK (30s timeout ok pro malé regiony), nebo přepnout na Claude in Chrome?

Bez těchto tří odpovědí bych začal commitovat věci které nejsou skutečně ověřené podle tvého nového pravidla. Zastavuji se ne z lenosti, ale protože "necommituj nic klikem neověřeného" v kombinaci s 30s screenshot timeoutem = musím se zeptat.

_Napsáno: 2026-07-14_
