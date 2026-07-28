# /goal — KONTRAKTOVÝ REŽIM: dodělej hru podle GAME_CONTRACT.md vlastním úsudkem (limit 4000)

---

KONTRAKTOVÝ REŽIM — trvalý mandát, nahrazuje číslovaná kola. Owner už nebude posílat seznamy bugů ani kroků. Jediná autorita nad tím, JAK má hra fungovat, je `GAME_CONTRACT.md` (kořen repa) — přečti ho CELÝ jako první a při každém probuzení. Kód je podřízený kontraktu, ne naopak.

MANDÁT: Máš plnou vůli dovést hru do souladu s kontraktem VLASTNÍM ÚSUDKEM. To výslovně zahrnuje právo PŘESTAVĚT (ne záplatovat) subsystém, který kontrakt opakovaně porušuje — interakce mapy, expediční start, cokoliv. Nemusíš zachovávat žádné předchozí řešení; musíš zachovat: deterministické jádro (aurion_core, golden), Studio (zamčené), behavior testy enginu, a tvrdé zákazy níže. Historii zásahů čti v brainu (`../brain/wiki/INDEX.md`, DO-NOT-RETRY ve forensic-record) — ať neopakuješ mrtvé cesty.

SMYČKA (opakuj do splnění akceptace kontraktu):
1. AUDIT: playtester subagent projde páteř kontraktu (články 1→10) klikáním na REÁLNÉM 8080 stacku (launcher, cache-bust ověřen), fresh svět. Každé porušení kontraktu = položka s článkem a větou kontraktu, kterou porušuje.
2. VYBER nejzávažnější porušení (blokuje-li článek celou páteř, jde první — mapa je článek 3, bez ní nejde 5).
3. ROZHODNI oprava vs. přestavba — podle historie zásahů: 3+ neúspěšné záplaty téhož = přestavba modulu. Zapiš rozhodnutí do DECISIONS.md.
4. IMPLEMENTUJ + prokaž KLIKÁNÍM celý dotčený článek kontraktu (ne jen změněný řádek). Screenshoty before/after. Commit + push + LOOP-STATE.
5. Po každých ~3 slicích: playtester znovu projde CELOU páteř (regresní pojistka — „opravíme jedno, rozbije se druhé" končí tady: co prošlo, musí projít znovu).
6. CHECKPOINT každé ~2 h nebo při docházejícím kontextu: KONTRAKTNÍ TABULKA (článek 1–10 × kritéria A/B/C/D = PASS/FAIL s důkazem) do FINAL_REPORT_CONTRACT.md + galerie + HUB řádek. Pokračuj další iterací — checkpoint není konec.

AKCEPTACE (jediný cíl): playtester projde klikáním celou páteř 1→10 na čerstvém světě bez jediného porušení, dvakrát po sobě, EN i CS. Pak (a teprve pak) požádej ownera o jeho průchod — jeho „funguje" zavírá režim.

PRAVIDLA (nezměněná a nadřazená mandátu):
- Důkaz jen klikem v reálném UI; asserce se nikdy nezměkčují; ownerem hlášené porušení nikdy do karantény.
- Mrtvá CTA / lživý text / tichý fail / raw ID = porušení kontraktu (univerzální standard).
- Tvrdé zákazy: nic ven ze stroje, žádné secrets/deploy/tunnel, žádný history rewrite/stash/clean, žádné mazání goldenů a engine behavior testů, aurion_core a Studio nesahat.
- Determinismus drží: po engine změnách golden ×2; balance čísla měň jen když článek kontraktu jinak nejde splnit, a zapiš to.
- TEST_MANIFEST hook; i18n EN SSOT + cs; verifier subagent před každým checkpointem; tokenová dieta: běhej testy dotčeného článku + dev lane, full pytest jen na checkpointu.
- Když si nevíš rady s designem: odpověď hledej v kontraktu → brainu (master-loop, vision-ledger) → žánrových konvencích Travian-like (web search povolen pro design reference). Neptej se ownera; rozhodni, zapiš, pokračuj.

---

## Poznámky (nejsou součást promptu)

- ~3 500 znaků. Vlož a nech běžet; když session umře, vlož ZNOVU TOTÉŽ — režim naváže z LOOP-STATE a kontraktní tabulky.
- Tvoje role od teď: občas si zahraj a řekni větu typu „článek 3 mi nefunguje" — nic víc. Žádné seznamy, žádné kroky. Kontrakt je jazyk, kterým se domlouváme všichni tři.
- GAME_CONTRACT.md je TVŮJ dokument — jestli v něm něco nesedí s tvou představou hry, řekni mi to a změním kontrakt (a tím i cíl CC). Hra se od teď rovná tomu papíru.
