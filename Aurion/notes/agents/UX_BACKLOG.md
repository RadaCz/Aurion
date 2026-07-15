<!-- MIRROR — auto-copied from .agents/fable/UX_BACKLOG.md — DO NOT EDIT HERE, edit the source. This mirror is regenerated at the end of every round. -->
<!-- Source of truth: Aurion/.agents/fable/UX_BACKLOG.md (gitignored) -->

# AURION — UX Backlog (Travian-srovnání)

**Datum:** 2026-07-08 · **Zdroj:** Radkovo vlastní hraní v708 (60-bodová kritika vs. Travian) · **Princip:** repo = paměť; taháme mířeně, ne všechno naráz.

## Tvrdý verdikt (jádro)

Aurion zatím nemá dominantní **village / map / queue** strategickou kostru. Systémy jsou postavené, ale prezentované jako **modály a eventy** → hráč cítí „klikám okna", ne „spravuju živou vesnici ve světě, kde každé rozhodnutí stojí čas, suroviny, vojsko a riziko". Pod tímhle jedním problémem leží ~40 z 60 bodů.

**Důležité:** Aurion NENÍ čistý klon Travianu (GDD = Travian × Mount&Blade × D&D). Gear-squady, hrdina, deterministický combat, PvE textovky, crafting jsou správně a Travian je nemá. Slabší je zatím travianská **čitelnost, ekonomika, mapa, vesnice, fronty a vojenská logistika**.

---

## ✅ HOTOVO (brief 2026-07-08, pushed origin/main)

- **P0 — debug smetí ven** (`32ae2fb`): Technical proof + forensika + „· tick N" za `?debug=1` (default off); „Action rejected" pryč z válečných reportů + railu (toast zůstává); interní ID (v_/npc_/guest_/expedition key) → i18n human názvy; „Paused" → „Lokální test pozastaven". Pozn.: design-token playground (#22) a z-index text (#23) v buildu NEBYLY — jen v chat-mockupu.
- **Active Orders** (`3380b49`): jeden trvalý panel (`active_orders.js`, #activeOrdersDock) = build + train + research + marches (in/out/return) + ETA; staré build-queue/marches docky sloučeny (skryté). Mezera nahlášena: `status.queues.train` nemá per-item finish tick → trénink bez fake ETA.
- **Modal → panel** (`28a830b`): research + expedice z fullscreen modalů na panely v #view (resource bar + Active Orders zůstávají vidět); army už panel byl. D&D expedition scéna zůstává focused overlay (sub-interakce) — možný follow-up.
- **Čitelná strategická mapa** (`01812b0`, #2/#49 částečně): vybraná dlaždice ukazuje **vzdálenost** (Chebyshev z coords, deterministicky) + **čas pochodu** (jen z backend `travel_ticks` na deck targetu — Step 0 potvrdil že backend pre-send ETA dává; nefejkuju, non-deck dlaždice = jen vzdálenost). V sidePanel i fullscreen bottom-sheet. **Legenda** teď sdílená + ve fullscreen taky, rozlišuje typy cílů (moje modrá / rival shield / NPC / kobka / oáza / mlha). Filtry/fog/faction tinty/march arrows/recommended zachovány. Guard `enemy-shield` respektován.
- **Vesnice = strategická kotva** (`614ad1e`, #1/#35 částečně): village command bar v dominantní fullscreen vesnici = bottleneck (economy_pressure) + doporučená budova jako gold click-chip (→ přepne view + vybere slot + otevře inspektor) + storage %. Interior view zvýrazňuje i doporučenou center budovu. Inspektor už měl level/cost ✓✗/duration/lock/CTA. **Mezery nahlášené (nefejkuju):** per-building produkce +X/tick NENÍ ve status (`v.production` prázdné, jen agregát) → nesurfacnuto; #33 „[Build prereq]" resolve-CTA nejde (akce má jen `disabled_reason` string, ne strukturovaný požadavek) → inspektor ukazuje reason + chybějící suroviny, bez fake jump targetu. Storage chip gated na `resource_cap>0`.

Zbytek níže = backlog, tahá se mířeně podle toho, co reálné hraní zastaví.

---

## P0 — MUSÍ PRYČ z player buildu (levné, největší trust-per-effort)

- Design token paleta / Primary·Secondary·Ghost playground (#22)
- Z-index debug text „panel z1 → scrim z90 → modal z100" (#23)
- Interní ID: `tutorial_keyrun`, `Village 0` → lidské názvy („Abandoned Wood Camp", „Bandit Camp") (#17, #30)
- „Technical proof" defaultně viditelný → collapsible / dev-only (#16)
- „Action rejected" spam mezi válečnými reporty → toast při akci + system/error feed, seskupit, dát důvod + další akci (#5, #42)
- Nevysvětlený stav `Paused` nahoře → skrýt nebo vysvětlit („Local test paused") (#43)

## P1 — Travian-like kostra (highest impact)

- **Dominantní village screen**: budovy jako „můj base", stavební sloty, upgrade/fronta jako hlavní prvek, produkce vizuálně navázaná na budovy/fieldy, viditelný bottleneck (sklad/jídlo/populace), „další správný upgrade", čekání jako tlak (#1, #35)
- **Strategická mapa**: souřadnice, sousední vesnice, oázy/campy/nody, vzdálenosti, čas pochodu, vlastní/nepřátelské/neutrální cíle, faction hranice, fog/scout stav, barevné riziko (#2, #49)
- **Travel / ETA kostra**: „dorazí za X ticků", „vrátí se v ticku Y", jednotky mimo vesnici = nepoužitelné, fronta pohybů, incoming/outgoing, travel log, rally point, šipky pohybu na mapě (#3, #18)
- **Active Orders widget** (persistent): staví se / trénuje / research / outgoing / returning + ETA (#46)
- **Report → mapa → report smyčka**: open target on map, send same again, scout again, add to farm list, mark dangerous, previous reports from target (#47)
- **Farm list**: target, distance, last scout, expected loot, last result, recommended troops, repeat, risk, losses history (#41)

## P2 — Army Identity Loop

- Rally point jako obrazovka, ne karta v modalu (#8)
- Jednotky: available / away / wounded / training; doma vs mimo (#8, #31)
- Carry capacity, speed/ETA vs cíl, upkeep/crop spotřeba (#8, #31)
- Přesná sestava před odchodem, typ mise (raid/attack/scout/reinforce), cílové koordináty, co zůstane doma bránit (#8)
- Scout confidence + „Scout now" v kontextu s cenou/časem (#56)
- Risk/value estimate; taktika (agresivní tlak…) — co dělá, bonus, risk, counter, proč vyhrála (#57)

## P3 — Report center

- Typy reportů (útok/obrana/scout/trade/construction/research/alliance), filtry, ikony, tick, coords, útočník/obránce, tabulka ztrát, srovnání síly (#5)
- **Net value / loss-value ratio**: „Profitable raid: +86 value" / „Net: -23 value / +4 XP / target weakened" (#59)
- Save/mark report, repeat action, add-to-farm, open-on-map, scout-again (#5, #47)
- Reward modal → **battle summary panel**, ne lootbox popup; stejná velikost tlačítek ≠ stejná důležitost (#20, #54)
- Technical proof skrytý (#16)

## P4 — Vizuál / UX cleanup

- **Jeden jazyk** — z velké části hotovo (Track B: scout/feed/tutorial CS); zbývá combat headline + ostatní questliny (#11)
- Větší operační topbar: resources velké, production/tick, storage cap, crop/free crop, coords, tick, alerty (#13, #44)
- Kontrast/čitelnost (hnědá na béžové, šedá na šedé, tmavý text na tmavém buttonu) (#12)
- Míň modalů → stránky/panely (#9, #24)
- Vlastní SVG ikony místo emoji (konzistence napříč OS) (#38)
- Desktop layout s bočními panely (teď mobilní app natažená na 1920) (#14, #36)
- Mobil: žádné vnitřní scrolly, sticky CTA, velké hitboxy, větší close (#24, #45)
- CTA hierarchie: po vítězství max 3 jasné volby (Claim loot / Raid again / Open on map); replay+proof sekundární (#15)
- Přesné button texty (Send raid / Upgrade to lvl 2 / Train 5 militia), atmosféra až pod tím (#32)
- „Why cannot" u locků: „Requires Research Lab lvl 1 · chybí 30 clay · [Build]" (#33)
- Village identity: jméno, coords, populace, faction, threat, production summary — „moje pevnost" pocit (#34)
- Materiální parchment styl, konzistentní karty/tlačítka (#37)
- Sjednotit terminologii Hero / Commander / Velitel — jedno všude (#55)

## Design-clarity (rozhodnutí, ne jen UI)

- **PvE vs PvP štítky**: PvE camp / Player village / NPC village / Rift / Resource node / Dungeon / Expedition event (#25, #40)
- Expedition (async text/D&D) vs Dungeon (map-tile aktivita) jasně oddělit (#17)
- **Danger/threat vrstva**: incoming attack warning, defense status, wall/palisade, „protection ends at tick X", hostile scout detected, threat level, NPC retaliation (#27, #51)
- Obrana jako plnohodnotná hra (troops at home, reinforcement, defense report, stash/cranny) (#51)
- Alliance/social presence (nearby players, threats, diplomacy, trade, ranking) — aspoň místo v UI (#26)
- Ranking / progression tlak (population rank, atk/def points, hero XP, growth score) (#48)
- Neighbor awareness (7×7 okolí) (#49)
- Market/trade surfacing napojené na topbar/bottlenecky (#50)
- Population / expansion tlak (housing/cap, next outpost, territory) (#52)
- World state viditelný (events, region, season/tick phase, modifiers) (#39)
- **Ekonomická smyčka viditelná & klikací**: loot → shard → salvage → craft → gear → silnější jednotka → lepší raid (teď je to slogan) (#19, #54)
- Gear ↔ jednotka hloubka: kolik gearu, kdo nese, před/po síla, ztráta při smrti, salvage, equipped vs bez gearu (#28)
- Research ↔ budova ↔ jednotka ↔ raid payoff + fronta + „completes at tick X" (#7, #29)
- Quest/onboarding golden path viditelný (#21, #53)
- „Toto je test/tutorial" signpost (#60)

---

## ✅ Dobré — NEMAZAT

Army modal základ · enemy-unscouted stav · scout→raid→report vazba · battle replay (originální Aurion plus) · commander/gear bonus identita · „Victory" report už působí jako hra · research tree existuje (jen UX) · loot chain text ukazuje správný budoucí loop · resource bar má hodnoty + produkci · tick nahoře · bottom nav základ pro Telegram/mobile · technical proof (dobrý pro projekt, jen ne default pro hráče).

---

## ✅ Session 2 shipped (2026-07-08) — depth + coherence

Nad rámec P0/kostry dnes shiplo (~40 commitů, pushnuto): **combat depth** (formace per taktika + rout @25% + per-unit replay + watchable render), **scout jako reálná jednotka** (trénink+cena+riziko+trénovatelný v Kasárně), **hrozba/obrana** (incoming warning + zranitelnost + obranná bitva + NPC odveta), **craft ekonomika soft-unify** (Kovárna ozbrojí vesničany + equip náhled), **golden path** (vs1 spine 11→16 kroků). Reálné build/train časy jsou (label „Okamžitě" byl UI lež, opraveno). Jazyk: scout/feed/tutorial CS hotové (Track B).

### 🔴 Známé trhliny = priorita příště

1. ~~craft → equip → role UI~~ — **HOTOVO** (ověřeno 2026-07-11): `squad_workshop.js` Forge panel, instant craft (D3 gate netknutý), `71d9d9f`.
2. ~~SCOUT_COMPLETED~~ + 3. ~~RESEARCH_COMPLETED~~ — **HOTOVO** (ověřeno 2026-07-11): implementováno v `quests_v1.py`, zapojeno do `tutorial_questline_vs1.json`, testy `test_quest_enforce_scout_v1.py` + `test_quest_enforce_research_gear_v1.py`.
4. **Rout tuning** — faktor 120 čeká na playtest (feel). Stále otevřené, stále owner-gated.

---

## Kadence

- Tenhle soubor + `VISION_LEDGER.md` + `STATE.md` = paměť projektu.
- Hotové položky odškrtávej / přepisuj, nemaž — ať je vidět postup.
- Netahej P2–P4 naslepo ze self-play. Priorita se řídí tím, co reálné hraní (tvoje i cizí) zastaví.
