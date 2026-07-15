<!-- MIRROR — auto-copied from .agents/fable/VISION_LEDGER.md — DO NOT EDIT HERE, edit the source. This mirror is regenerated at the end of every round. -->
<!-- Source of truth: Aurion/.agents/fable/VISION_LEDGER.md (gitignored) -->

# AURION — Vize vs. Realita (Vision Ledger)

**Datum:** 2026-07-07 · **Verze:** v708 · **Autor:** Opus 4.8 (audit z repa, read-only)

## K čemu tenhle dokument je

Radek navrhl obrovskou hru a nemůže si všechny systémy pamatovat. **Tenhle soubor je ta paměť — ne Radkova hlava, ne paměť modelu mezi sezeními.** Vytažený z repa: content (`game/content/`, 23 domén / 67 JSON), design doky (`game/design/master_loop_v1.md`, `docs/gdd_v2_canon/`, `MVP_GDD_GAP_MATRIX.md`) a reálná UI vrstva (`aurion_web/`).

Dvě otázky, na které odpovídá:
1. **Co všechno je navržené** — ať se nic zas neztratí.
2. **Jak to sjednotit / zakomponovat** — každý systém má stav a verdikt, takže se dá vytahovat mířeně, ne všechno naráz.

**Jak číst stavy:**

| Stav | Význam |
|------|--------|
| **VIDÍ HRÁČ** | Je v UI, hratelné dnes |
| **BACKEND, SKRYTÉ** | Logika + content hotové, ale hráč to nevidí (bez UI / za `vertical_slice.ui_hide` / nezalinkované) — **nejlevnější výhry** |
| **JEN NÁVRH** | Content/design existuje, engine ne — nutno postavit |
| **ROZHODNOUT** | Rozporné nebo v limbu (viz konflikt níže) |

---

## Sjednocující páteř UŽ existuje

`game/design/master_loop_v1.md` je přesně ta „jak to sjednotíme" vize — spojuje systémy do jedné cesty:

**Expedice (PvE) → Výzkum (identita) → PvP nájezd → Kontrola regionu → Trh → Aliance → Sezónní dominance → Legacy (relikvie, další sezóna)**

Každý článek krmí další (expedice dávají klíče → výzkum → odemyká vyšší expedice a PvP bonusy; region control → ekonomika; atd.). Tohle není potřeba vymýšlet — je to napsané. Chybí to **vytáhnout k hráči a propojit**, ne navrhnout.

---

## ⚠️ Konflikt pravd — vyžaduje TVOJE rozhodnutí

V repu jsou dvě protichůdné „pravdy" a odtud pramení ten pocit chaosu:

- `docs/gdd_v2_canon/POST_MVP_BACKLOG.md` (**LOCKED**) říká, že **gear, crafting, magic, aliance, expedice, trh, více typů jednotek jsou ZAKÁZANÉ** dokud není MVP stabilní — „forbidden until explicitly moved into MVP scope by a deliberate decision."
- Jenže obsah i backend pro většinu z nich **se pak stejně postavil**, a `PRODUCT_TRUTH.md` (VS1 Travian Core Feel) je de facto do hry pustil.

**Důsledek:** tyhle systémy visí v limbu — postavené, ale „oficiálně zakázané", takže je nikdo nedotáhl do UI. Potřebují vědomé „odemčení" do scope (nebo naopak vyřazení). To je rozhodnutí, které umíš udělat jen ty — proto je tu vlajka, ne tichá oprava.

---

## Ledger — systém po systému

### Jádro smyčky (dnes hratelné)

| Systém | Návrh | Backend | Vidí hráč | Kde | Verdikt |
|--------|:---:|:---:|:---:|-----|---------|
| Vesnice / zakládání | ✓ | ✓ | **VIDÍ** (tab Vesnice) | `tick_runner`, `production_engine` | hotové |
| Suroviny + capy | ✓ | ✓ | **VIDÍ** (horní lišta) | `production_engine` | hotové |
| Build queue | ✓ | ✓ | **VIDÍ** (Vesnice) | `tick_runner` | hotové |
| Mapa / scout | ✓ | ✓ | **VIDÍ** (tab Mapa) | `target_deck`, `scout_intel` | hotové, vizuál slabý |
| Nájezd / bitva | ✓ | ✓ | **VIDÍ** (dvoustranný preview) | `battle_v1`, `raids` | hotové |
| Úkoly / tutoriál | ✓ | ✓ | **VIDÍ** („První den") | `tutorial_questline_vs1.json` | hotové, angličtina leaká |

### Postavené, ale hráč nevidí (nejlevnější výhry)

| Systém | Návrh | Backend | Vidí hráč | Kde | Verdikt |
|--------|:---:|:---:|:---:|-----|---------|
| **Expedice (D&D textovka)** | ✓ | ✓ | **VIDÍ HRÁČ** (nav „🧭 Výprava" → Síň výprav → D&D scény) | `pve_expedition_mvp_v1.py`, `expedition_content_loader.py` + 19 content; UI `expedition.js::openExpeditionHallModal` (nav entry) + existující `openExpeditionModalFromDetail` renderer | **VIDÍ HRÁČ** (2026-07-08, commit surface expedition) — renderer existoval, chyběl dosažitelný vstup |
| **Weapon → jednotka** (voják + zbraň = typ) | ✓ | ✓ | **VIDÍ HRÁČ** (figurky + zbraňový chip v Armádě/Combatu/Mapě) | `aurion_web/js/unit_figurine.js` + `assets/ui/unit_*.svg`; identita z `units_v1.json` + `gear_roles_v1.json` (militia→kopí/falanga/reaver-meč, archer→luk/ranger/assassin-dýka, scout→dýka) | **VIDÍ HRÁČ** (2026-07-08, commit surface weapon→unit) — cav/ram/catapult stále netrénované, nevytaženo |
| **Výzkumný strom** (identita: PvE/PvP/Eko) | ✓ | ✓ | **VIDÍ HRÁČ** (nav „🔬 Výzkum" → Strom výzkumu + expedice↔výzkum smyčka) | `research_surface_v1.py`, `research_tree_enhanced_v1.json`; UI `research.js::openResearchHallModal` (nav entry) + existující `renderResearchPanel` | **VIDÍ HRÁČ** (2026-07-08, commit surface research) — renderer existoval, chyběl nav vstup; smyčka expedice↔výzkum viditelná (cross-link), start výzkumu zůstává v lab panelu Vesnice |
| Dungeony | ✓ | ✓ | částečně (dungeon raid) | `dungeon.py` + 6 content | rozšířit surfacing |
| Hrdina / velitel + gear (D2/D3) | ✓ | ✓ | částečně (Armáda, gear panel) | `hero_market`, `gear_role_surface`, hero/squad gear | dotáhnout UI |
| Trh | ✓ | ✓ (v0) | **SKRYTÉ** (UI kód, není v navu) | `market_v0.py` | rozhodnout: vytáhnout vs. odložit |
| Aliance | ✓ | ✓ | **SKRYTÉ** (`alliance_hub.js`, není v navu) | `alliance_objectives.py`, tenký content | rozhodnout (viz konflikt) |
| Sezóna / legacy | ✓ | ✓ | částečně | `alliance_season_surface_v1.py` + content | dotáhnout |
| PvP (hráč vs hráč) | ✓ | ✓ | **jen backend** (0 UI) | `pvp_raid_mvp_v1.py` | rozhodnout |

### Jen návrh (engine chybí)

| Systém | Návrh | Backend | Vidí hráč | Kde | Verdikt |
|--------|:---:|:---:|:---:|-----|---------|
| **Magie** | ✓ (2 content) | ✗ NONE | jen label „Magie: odloženo" | `game/content/magic/` | postavit, nebo vědomě škrtnout |
| Frakce | ✓ (1 content) | ✗ NONE | tenké odkazy | `game/content/factions/` | rozhodnout |

---

## Doporučené pořadí vytahování (mířeně, ne všechno)

Ledger neznamená „postav všech 12 systémů" — to je past na 700 verzí. Znamená: **teď to vidíš celé**, a vytáhneme, co udělá hru celistvou a co hráči reálně narazí.

Nejlevnější + největší dopad na „působí to jako pořádná hra":
1. **Weapon → jednotka jako vizuál + identita** (figurky místo ikon; backend hotový) — přímý fix tvého screenshot-itchu.
2. **Expedice** (D&D textovka — 19 hotových lokací, backend hotový, chybí obrazovka a link v navu).
3. **Výzkum** (dává smysl expedicím a identitě hráče; propojí smyčku).

Až budou hrát lidi (roadmap Move 2), jejich blockery určí, co dál — depth se pak míří, nehádá.

---

## Kadence (ať se to zas neztratí)

- Tenhle soubor + `STATE.md` = paměť projektu. Udržuje ho model, ne Radkova hlava.
- Každý vytažený systém → přepiš jeho řádek na „VIDÍ HRÁČ" a přidej odkaz na UI.
- Před stavěním čehokoli ze sekce „Jen návrh / ROZHODNOUT" → vědomé rozhodnutí (konflikt pravd výše).

---

## Session 2 (2026-07-08) — combat/scout/threat/craft/golden-path shipped

Nad rámec surfacing wave dnes landly **reálné mechaniky + soudržnost** (~40 commitů, pushnuto):

- **Bitva = koukatelná řež** ✅ — formace per taktika + rout (zlom morálky @25% → přeživší utíkají) + per-unit stav v replay + render (figurky/HP bary/damage floaty). Combat je teď designové srdce (COMBAT_TACTICS_SPEC „watch replays"), ne shrnutí. Strop dat: agregát per strana, ne per-figurka.
- **Scout = reálná jednotka** ✅ — trénink (30w/20f, Kasárna) + spotřeba + deterministické riziko ztráty dle obrany + no-scouts guard.
- **Hrozba / obrana** ✅ — incoming warning + obranný stav (zranitelnost když je vojsko pryč) + sledovatelná obranná bitva; NPC odveta triggeruje po raidu.
- **Craft ekonomika (soft-unify)** ✅ — Kovárna (workshop) = ozbroj vesničany; equip náhled „N vesničanů → typ · tier · síla před→po".
- **Golden path** ✅ — vs1 spine 11→16 kroků (ekonomika→armáda→scout→boj→obrana→Kovárna→trh→expedice→dungeon), content-only.

### 🔴 Známé trhliny = priorita příště (nejsou zalepené, jsou nahlášené)
1. ~~craft → equip → role UI~~ — **HOTOVO**, ověřeno 2026-07-11 (viz STATE.md/UX_BACKLOG.md).
2. ~~SCOUT_COMPLETED~~ + 3. ~~RESEARCH_COMPLETED~~ quest podmínky — **HOTOVO**, ověřeno 2026-07-11.
+ rout faktor 120 čeká na Radkův playtest (feel). Stále otevřené.
