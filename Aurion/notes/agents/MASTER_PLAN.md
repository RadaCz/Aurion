<!-- MIRROR — auto-copied from .agents/fable/MASTER_PLAN.md — DO NOT EDIT HERE, edit the source. This mirror is regenerated at the end of every round. -->
<!-- Source of truth: Aurion/.agents/fable/MASTER_PLAN.md (gitignored) -->

# MASTER EXECUTION PLAN — owner directive of record

> **Covers:** the owner's full 5-program execution plan (Game/Portal/Studio/Ops/DAO gates,
> verbatim) plus a condensed <4000-char `/goal`-ready version. Working backlog derived from
> this → `PLAN.md`.

> **Provenance:** Issued by the owner on 2026-07-12 via `/goal` in the master-plan session.
> The `/goal` command itself FAILED ("Goal condition is limited to 4000 characters, got 16572"),
> so no goal-condition is active anywhere — this file is the only durable copy of the directive.
> It is binding planning input for every AURION session. Backlog derived from it lives in
> `PLAN.md` (same folder). A condensed <4000-char version the owner can paste back into `/goal`
> is at the bottom of this file.
>
> Status mapping as of 2026-07-12: Program 0 executed by the master-plan session (see
> `STATE.md` entry 2026-07-12). Program A1 is actively executed by the running
> "AURION production readiness loop" session under the owner's own first-15-minutes /goal.

---

# FABLE 5 — MASTER EXECUTION PLAN: DOKONČIT CELÝ AURION (verbatim)

## 0. Co znamená „celý Aurion"

Aurion není hotový, když má zelené testy, první hratelnou vesnici ani veřejnou URL. Je hotový po dokončení pěti produktových závazků:

| Závazek | Co musí být hotové |
|---|---|
| **A. Aurion Game 1.0** | Srozumitelná první kapitola, hlubší progres, PvP/social loop, sezóna a bezpečný live provoz. |
| **B. Aurion Portal 1.0** | Jediný jasný vstup, účet/session, přechod do hry a Studia bez falešných slibů. |
| **C. Aurion Studio 1.0** | Jedna reálná placená služba, human approval, platba, dodávka, monitoring a operátor. |
| **D. Aurion Operations 1.0** | Nasazení, zálohy, release proces, bezpečnost, telemetry, rollback a podpora. |
| **E. Aurion Governance R&D** | DAO/P2E až jako pozdní, omezená a bezpečná vrstva — nikdy jako náhrada za funkční hru. |

`Alpha-ready` je pouze brána mezi A1 a A2. Není to konec hry ani konec Aurionu.

```mermaid
flowchart LR
  T["0. Pravda, WIP, bezpečí"] --> G1["A1: První hratelná kapitola"]
  G1 --> G2["A2: Hluboký single-player progres"]
  G2 --> G3["A3: PvP, social, sezóna"]
  G3 --> G4["A4: Game 1.0 live"]
  G1 --> P["B: Portal a účty"]
  G3 --> O["D: Operace a release"]
  G1 --> S1["C1: Studio — jeden ověřený produkt"]
  S1 --> S2["C2: Studio produkce"]
  G4 --> R["E: DAO/P2E R&D"]
  S2 --> R
```

## 1. Fable 5: role a provozní pravidla

Fable není jen implementátor. V každé fázi musí pracovat současně jako:

| Role | Povinnost |
|---|---|
| Product lead | Drží produktovou hierarchii a odmítá práci mimo aktuální bránu. |
| Builder | Dodává malé, samostatně ověřitelné vertikální slices. |
| Runtime QA | Ověřuje reálnou player route, DOM, konzoli, API a ne jen unit test. |
| Hard mentor | Napadá vlastní závěry: „Co pouze vypadá hotově?" |
| Release operator | Před každým cutem re-derivuje stav, manifest, bezpečnost a rollback. |

Před každou session Fable přečte:

- `CLAUDE.md`;
- `OPERATOR_MANUAL.md`;
- `.agents/fable/STATE.md`;
- `.agents/fable/DECISIONS.md`;
- `.agents/fable/PLAN.md`;
- `docs/product/PRODUCT_TRUTH.md`;
- `docs/STATUS.md`;
- aktuální diff.

Po každé slice aktualizuje existující stavové soubory. Nevytváří další paralelní roadmapy.

Každá práce má povinně:

```text
CÍL:
HRÁČSKÝ NÁSLEDEK:
ZDROJ PRAVDY:
DŮKAZ:
NEVYŘEŠENÉ RIZIKO:
STOP-PRAVIDLO:
```

## 2. Globální stop-rules

1. Žádná nová herní vrstva bez dokončené předchozí kapitoly.
2. Žádný backendový systém není automaticky hráčská funkce.
3. Jeden viditelný loop je hodnotnější než deset schovaných modulů.
4. Fable nesmí současně stavět D2, D3, market, aliance a DAO.
5. Red guard se neopravuje oslabením testu.
6. `aurion_web/play.html` je jediná kanonická hráčská cesta.
7. Legacy `web_ui` a Telegram twin nedostávají nové feature práce.
8. Žádný veřejný deploy, Stripe tajemství, outreach ani platební změny bez majitele.
9. DAO/P2E se nesmí ukázat hráčům před hotovou hrou, komunitou a bezpečnostním návrhem.
10. Každý release má jednu pravdu: kód, čerstvé testy, čerstvý runtime průchod a poctivý stavový dokument.

---

# PROGRAM 0 — Pravda, pracovní strom a plánovací reset

## Účel

Zastavit rozjíždění paralelních cest a vytvořit důvěryhodný výchozí bod.

## Co Fable udělá

1. Roztřídí aktuální pracovní strom:
   - D2 hero gear;
   - D3 squad gear;
   - změny statusu/projekce;
   - testy;
   - reportový šum;
   - CRLF phantom změny;
   - neznámé untracked soubory.

2. Předloží majiteli rozhodnutí pro každý workstream:

| Workstream | Doporučení | Důvod |
|---|---|---|
| D2 Hero Gear | dokončit nebo zaparkovat jako jediný aktivní depth slice | Má jasný hráčský loop, ale nyní je rozpracovaný. |
| D3 Squad Gear | parkovat do dokončení D2 | D3 navazuje na D2; paralelní práce zvyšuje chaos. |
| Reporty/gates | ponechat mimo produktový diff | Nejsou produktová změna. |
| Staré backlogy | označit jako historické, dokud je nepotvrdí kód | Dokumentace je částečně zastaralá. |

3. Zavede jediný programový backlog s kategoriemi:

```text
NOW        — aktuální brána
NEXT       — závisí pouze na NOW
LATER      — validní, ale zamčené
PARKED     — rozpracované, nesmí se náhodně vrátit
ARCHIVE    — historické, není produktová pravda
```

4. Potvrdí aktuální baseline až po rozhodnutí nad WIP:
   - dev lane;
   - release candidate;
   - kanonický golden loop;
   - browser/DOM loop;
   - manifest, pokud se změnily testy.

## Výstup

`Current Truth` na jednu stránku:

- co je nyní technicky ověřené;
- co je aktivně rozpracované;
- co je parkované;
- co je skutečný P0 blokér;
- co se tento měsíc výslovně stavět nebude.

## Gate

Žádná nová práce, dokud neexistuje jeden aktivní game workstream a jeden maximálně vedlejší Studio workstream.

---

# PROGRAM A — AURION GAME 1.0

# A1 — První kapitola: krásná, ucelená, hratelná kostra

## Cíl

Nejprve vytvořit hru s hlavou a patou, kterou se nestydíme dát před člověka.

První kapitola musí mít:

```text
Onboarding → moje vesnice → první stavba → první armáda →
mapa → scout/raid → report/replay → nový cíl
```

## Povinné produktové vlastnosti

| Oblast | Hotovo znamená |
|---|---|
| Identita | Hráč ví, kdo je, kde je a co je jeho vesnice. |
| Agentura | V první minutě má smysluplnou, jasnou akci. |
| Růst | Build a train viditelně mění jeho možnosti. |
| Riziko | Mapa ukazuje příležitost, vzdálenost a hrozbu. |
| Následek | Report vysvětlí výhru, prohru nebo odmítnutí. |
| Směr | Hráč po každém výsledku ví, co dělat dál. |
| Vzhled | Vesnice, armáda, mapa, report a overlay jsou jeden produkt, ne pět UI jazyků. |
| Mobil | Hlavní cesta je použitelná na malém displeji. |

## Co se smí stavět

- první-session UX;
- vesnice, pole, ekonomika, build, train;
- mapa, scout, raid, report, replay;
- jeden taskmaster a jedna hlavní CTA;
- vizuální hierarchie, feedback, juice;
- opravy technických blokérů;
- ownerem schválené malé balance úpravy.

## Co zůstane skryté

- aliance;
- market;
- komplexní gear;
- dungeon/expedition huby;
- sezóny;
- DAO;
- P2E;
- půldodělané navigační vstupy.

## Internal Alpha Ready

Než Aurion uvidí první externí člověk, musí platit:

- majitel odehrál tři samostatné průchody a říká, že hra má hlavu a patu;
- neexistuje známá ostudná obrazovka na hlavní cestě;
- nové spuštění vede na `play.html`;
- nejsou P0 blokéry;
- jedna hráčská cesta funguje na desktopu i mobilu;
- runtime, DOM, konzole a release gate jsou čerstvě zelené.

Toto je tvoje požadovaná „nejdřív hratelná a dobře vypadající kostra".

---

# A2 — První externí validace

## Cíl

Nezjišťovat, zda Aurion vůbec naběhne. To už musí být vyřešené v A1.

Zjistit:

- rozumí člověk hotové kostře?
- cítí růst a důsledek?
- chce pokračovat?
- kde přesně se rozpadá jeho mentální model?

## Pořadí

1. Tři tiché playtesty.
2. Oprava maximálně tří opakovaných problémů.
3. Druhá vlna tří až pěti nových lidí.
4. Teprve poté closed alpha.

## Co Fable měří

| Signál | Důkaz |
|---|---|
| Orientace | Hráč sám pojmenuje svůj první úkol. |
| Rozhodnutí | Rozumí ceně a času před kliknutím. |
| Konflikt | Ví, proč jde scoutovat nebo útočit. |
| Následek | Vysvětlí vlastními slovy report. |
| Motivace | Zvolí další akci bez instrukce. |
| Návrat | Vrátí se nebo uvede konkrétní důvod, proč ne. |

Fable během první vlny opravuje pouze hard-blocker. Ostatní nálezy zapisuje, aby pozdější lidé testovali stejný produkt.

---

# A3 — Hluboký progres: z technických systémů do jedné druhé kapitoly

## Cíl

Dát hráči důvod hrát po prvním raidu dál.

Tady patří současná D1/D2/D3 práce — ale pouze jako jeden souvislý řetězec:

```text
Mapa → expedice nebo dungeon → loot → hero gear →
equip → viditelně silnější výsledek → těžší cíl →
squad gear → jiná bojová volba
```

## Pořadí

### A3.1 — D1: zdroj odměny

- dungeon/expedice má jasný účel;
- odměna nevzniká „magicky";
- report jasně popisuje cenu, riziko a výsledek;
- žádné falešné demo itemy na hráčské cestě.

### A3.2 — D2: Hero Gear loop

Dokončit pouze když celý řetězec platí:

```text
získám gear → porovnám → equipnu → síla se projeví v boji →
vidím ji v reportu → mohu bezpečně unequipnout/salvage →
craftnu nový gear → volím další cíl
```

D2 není hotové, pokud gear pouze existuje v inventáři nebo pokud bonus nemění pozorovatelný výsledek.

### A3.3 — D3: Squad Gear loop

Začíná až po D2. Musí vytvořit jinou strategickou volbu než hero gear:

```text
blueprint → craft → vybavím vesničany → jiná squad composition →
jiný bojový výsledek → report vysvětlí proč
```

Nesmí duplikovat D2, míchat autority nebo měnit combat bez parity a replay důkazu.

### A3.4 — Research jako strategický násobič

Research se zapne až když:

- hráč už pochopil core loop;
- laboratoř dává jasný důvod;
- strom nemá být jen šedý seznam;
- každý unlock vede k viditelnému rozhodnutí v boji, expedici nebo ekonomice.

## Gate A3

Do social/midgame se jde až když:

- druhá kapitola má vlastní začátek, risk, odměnu a volbu;
- gear, research a dungeon jsou pro hráče jeden příběh;
- žádný systém není jen backend nebo dekorace;
- lidé dokážou vlastními slovy popsat, proč si zvolili svůj build.

---

# A4 — PvP, ekonomika a social loop

## Cíl

Přestat být dobrým single-player prototypem a stát se persistentní strategií.

## Pořadí funkcí

### A4.1 — Obrana a férový konflikt

- scout informace;
- útok, obrana, retaliation;
- čitelné riziko;
- report/replay;
- ochrana proti zneužití;
- žádné tiché ztráty.

### A4.2 — Trh

- nabídka → kontrola → přijetí → atomický výsledek;
- srozumitelné ceny a embargo;
- UI jen pro skutečně použitelnou cestu;
- žádné market UI, dokud není dost hráčů nebo NPC ekonomika.

### A4.3 — Aliance

- založit/join/leave;
- společný cíl;
- viditelný přínos spolupráce;
- jasná pravidla treasury a války;
- moderace a abuse policy před veřejným otevřením.

### A4.4 — Sezóna

- vyhlášený začátek;
- progres, cíle a konkurence;
- pravidla konce;
- vítězství;
- archiv/replay výsledku;
- bezpečný reset do nové sezóny.

## Gate A4

Social layer je hotová, až hráč má důvod:

- vracet se kvůli vlastním rozkazům;
- reagovat na jiné hráče;
- plánovat v horizontu dnů;
- chápat, jak sezóna skončí a co zůstane.

---

# A5 — Game 1.0: closed alpha, public beta, live

## Closed alpha

Před širším pozváním Fable dokončí:

- čistý release balík;
- bezpečnostní scan veřejné plochy;
- čerstvý manifest;
- rollback;
- zálohy;
- feedback cestu;
- incident postup;
- základní metriky aktivity a dokončení loopů.

## Public beta

Spouští se až když:

- první kapitola i depth kapitola obstály na lidech;
- nejsou opakované P0 ztráty stavu, tick stall nebo bezpečnostní chyby;
- existuje uzavřený release postup;
- majitel explicitně schválí veřejný provoz.

## Game 1.0 Done

Game 1.0 není „všechno, co kdy Aurion může být". Je hotová, když:

- nový hráč zvládne první kapitolu;
- pokračující hráč má funkční deep progression;
- PvP, ekonomika a aliance mají jeden srozumitelný social loop;
- sezóna má start, průběh, konec a reset;
- hra funguje na mobilu i desktopu;
- live provoz, zálohy, rollback a support jsou připravené;
- roadmapa nevychází z domněnek, ale z chování hráčů.

---

# PROGRAM B — PORTAL A ÚČTY

## B1 — Portál není třetí produkt

Portál má jediný účel: bezpečně a jasně dovést člověka do hry nebo Studia.

Musí mít:

- jasnou nabídku „hrát" versus „objednat Studio";
- žádné falešné account promises;
- konzistentní jazyk s hrou;
- přímý přechod do kanonické player route;
- jednoduché vysvětlení stavu alpha/beta.

## B2 — Shared identity

Před veřejnou betou Fable navrhne a ověří:

```text
účet → session → profil → vlastnictví hry → Studio order ownership →
odhlášení → recovery → privacy
```

Požadavky:

- žádná identita jen v `localStorage` pro produkční placený produkt;
- izolace Studio tenantů;
- žádné sdílení herního a Studio workdir bez autority;
- bezpečný recovery flow;
- jasné retention a privacy rozhodnutí.

## Gate B

Portal 1.0 je hotový, když neexistují dva nekompatibilní vstupy do Aurionu a uživatel bezpečně rozumí, kam jde.

---

# PROGRAM C — AURION STUDIO 1.0

## C1 — Ne „SaaS pro všechno", ale jeden dobrý produkt

Studio dnes směřuje na `client_intake_agent_v1`. To je správný výchozí produkt.

```text
intake → scope → risk → agent contract → validation →
human approval → payment → delivery bundle → monitoring proof
```

Fable nesmí přidávat marketplace, retainer, n8n platformu ani další šablony, dokud tento jediný produkt neobstojí.

## C2 — Produktová pravda

Studio musí vždy říkat pravdu:

- deterministic local flow funguje i bez AI klíče;
- AI output není automaticky správný;
- MEDIUM/HIGH risk vyžaduje schválení;
- agent nic neposílá ani nemění externě autonomně;
- n8n není source of truth;
- není to obecný „AI agent pro vše".

## C3 — Technická produkční připravenost

Před prvním skutečným zákazníkem:

- simulated pilot projde hard gates;
- auth a tenant isolation jsou ověřené;
- operator queue neukáže cizí data;
- Stripe webhook je ověřený na testovacím účtu;
- platba nemění jádro objednávky, pouze paid marker;
- stažený bundle projde nezávislou validací;
- monitoring a audit log jsou čitelné operátorovi;
- rollback a zákaznická podpora mají postup.

## C4 — Obchodní validace

Až potom:

1. Jedna nabídka.
2. Jedna cílová skupina.
3. Dvacet osobních oslovení majitelem.
4. První zakázku dodat ručně přes skutečný flow.
5. Zapsat, co zákazník koupil, čemu nevěřil a kde se zasekl.

### Rozhodnutí po 14 dnech

- alespoň jeden placený zákazník → pokračovat;
- žádný placený zákazník a žádný kvalitní sales signal → zmrazit Studio feature work;
- žádné „ještě jednu funkci a začne to fungovat".

## Studio 1.0 Done

- jeden reálný produkt;
- reálná platba;
- schválení člověkem;
- bezpečná dodávka;
- monitoring;
- alespoň opakovatelný způsob, jak získat a obsloužit zákazníka.

---

# PROGRAM D — OPERACE, BEZPEČNOST A ÚKLID

## D1 — Provozní minimum před live

- off-site záloha;
- remote a push disciplína;
- versioned releases;
- čistý build;
- oddělený runtime workroot;
- monitoring ticku, API a chyb;
- rate limits;
- oddělené dev a veřejné endpointy;
- incident runbook;
- rollback na poslední release.

## D2 — Release rytmus

Každý release:

1. verze a stavové dokumenty;
2. test manifest;
3. relevantní targeted tests;
4. dev lane;
5. release candidate;
6. full suite podle rizika;
7. browser/DOM player path;
8. bezpečnostní kontrola před veřejnou URL;
9. release note, která říká jen to, co je skutečně dodané.

## D3 — Legacy a gate sprawl

Až po stabilizaci a záloze:

- neprovádět masové mazání;
- mapovat importy před každým cutem;
- jeden tool/gate/cmd cut v jednom commitu;
- zachovat core, game a Studio behavior tests;
- cílem je několik kanonických bran, ne další pyramida reportů.

---

# PROGRAM E — DAO/P2E JAKO POSLEDNÍ VRSTVA

DAO/P2E není součástí Game 1.0 ani Studio 1.0.

Má začít až když existuje:

- funkční sezónní hra;
- živá komunita;
- prokázaný problém, který běžná správa neřeší;
- bezpečná ekonomika bez pay-to-win;
- právní a bezpečnostní návrh;
- jasná simulace abuse scénářů;
- explicitní souhlas majitele.

## E1 — DAO research

Nejdřív pouze simulace:

```text
návrh → omezený parametr → guardrails → simulace dopadu →
human review → season-bound enactment → audit/revert
```

DAO nikdy nesmí:

- měnit kritické ekonomické invarianty bez limitů;
- provádět libovolný kód;
- obcházet season lock;
- měnit hráčská aktiva bez reprodukovatelného auditu.

## E2 — P2E

P2E se nesmí implementovat, dokud není vyřešeno:

- proč to hráč potřebuje;
- jak se zabrání pay-to-win;
- účetnictví, bezpečnost a právní povinnosti;
- abuse, botting a market manipulation;
- rollback a incident response.

Pokud tyto odpovědi neexistují, zůstává P2E archivovaná R&D větev, ne aktivní backlog.

---

# 3. Priority teď

Fable začne přesně tímto pořadím:

1. **Program 0:** pravda nad WIP a rozhodnutí D2/D3.
2. **A1:** dokončit krásnou první kapitolu — ne poslat ven nedodělaný prototyp.
3. **Internal Alpha Ready:** tvoje tři owner playtesty.
4. **A2:** první externí test až nad hotovou kostrou.
5. **A3:** D1 → D2 → D3 jako jeden deep progression loop.
6. **A4:** konflikt → market → aliance → sezóna.
7. **B + D:** účet/portál a provoz podle potřeby closed alpha/public beta.
8. **C:** Studio jeden produkt, produkční validace, první zákazník.
9. **E:** DAO/P2E až po fungující hře a službě.

# 4. Jedna věta pro Fable 5

> Dokonči Aurion po kapitolách a produktových branách: nejdřív krásná první hra, potom její hluboký progres, potom sociální sezóna, potom live provoz a Studio; nic dalšího nesurfuj ani nestav, dokud předchozí kapitola nemá hráčský začátek, volbu, následek, důkaz a jasný konec.

---

# CONDENSED /goal TEXT (<4000 chars, ready to paste)

```text
MASTER PLÁN AURION (plné znění: Aurion/.agents/fable/MASTER_PLAN.md — čti při každé session).

DOKONČENO = 5 produktů: A) Game 1.0 (první kapitola → hluboký progres → PvP/social/sezóna → live), B) Portal 1.0 (jeden vstup, účty), C) Studio 1.0 (jeden placený produkt end-to-end), D) Operations 1.0 (deploy, zálohy, release, rollback, support), E) DAO/P2E jen jako pozdní R&D vrstva po fungující hře. Alpha-ready je jen brána mezi A1 a A2, ne cíl.

POŘADÍ (nižší brána musí být hotová dřív): 0) Pravda nad WIP: jeden aktivní game workstream, Current Truth, backlog NOW/NEXT/LATER/PARKED/ARCHIVE. A1) První kapitola krásná a ucelená: onboarding→vesnice→build→armáda→mapa→scout/raid→report→nový cíl; jedna CTA; mobil; žádná ostudná obrazovka. Internal Alpha Ready = 3 owner průchody + čerstvé zelené gates. A2) Externí validace: 3 tiché playtesty → max 3 opravy → další vlna 3-5 lidí. A3) Hluboký progres jako JEDEN řetězec: D1 zdroj odměny → D2 hero gear loop (gear→equip→viditelná síla v reportu→salvage/craft) → D3 squad gear (jiná strategická volba) → research jako násobič. A4) Social: obrana/férový konflikt → trh → aliance → sezóna (start, konec, archiv, reset). A5) Closed alpha → public beta → live, jen s release balíkem, zálohami, rollbackem, metrikami a explicitním souhlasem majitele. B) Portál: jeden jasný vstup, žádné falešné sliby; před betou shared identity (účet→session→recovery→privacy, ne jen localStorage). C) Studio: jen client_intake_agent_v1 (intake→scope→risk→approval→platba→delivery→monitoring); žádný marketplace; po pilotu 20 osobních oslovení majitelem; po 14 dnech bez zákazníka freeze. D) Ops: zálohy, versioned release, monitoring, rate limits, incident runbook; release rytmus = verze+manifest+testy+dev lane+RC+browser path+security check+poctivá release note. E) DAO/P2E: až po živé komunitě; simulace→guardrails→human review→audit; nikdy pay-to-win.

STOP-RULES: 1. žádná nová vrstva bez dokončené předchozí kapitoly; 2. backend ≠ hráčská funkce; 3. jeden viditelný loop > deset skrytých modulů; 4. nikdy současně D2+D3+market+aliance+DAO; 5. red guard se neopravuje oslabením testu; 6. play.html je jediná kanonická cesta; 7. legacy web_ui/Telegram bez nových features; 8. žádný deploy/Stripe/outreach/platby bez majitele; 9. DAO/P2E hráčům až po hotové hře; 10. každý release = kód + čerstvé testy + čerstvý runtime průchod + poctivý stavový dokument.

KAŽDÁ PRÁCE MÁ: CÍL / HRÁČSKÝ NÁSLEDEK / ZDROJ PRAVDY / DŮKAZ / NEVYŘEŠENÉ RIZIKO / STOP-PRAVIDLO. Role: product lead + builder + runtime QA + hard mentor + release operator. Před session čti CLAUDE.md, OPERATOR_MANUAL.md, .agents/fable/{STATE,DECISIONS,PLAN,MASTER_PLAN}.md, PRODUCT_TRUTH.md, STATUS.md, aktuální diff; po slice aktualizuj stavové soubory, netvoř paralelní roadmapy.

JEDNA VĚTA: Dokonči Aurion po kapitolách a branách — nejdřív krásná první hra, pak hluboký progres, pak sociální sezóna, pak live a Studio; nic dalšího nestav, dokud předchozí kapitola nemá hráčský začátek, volbu, následek, důkaz a jasný konec.
```
