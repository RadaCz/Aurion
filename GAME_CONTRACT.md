# AURION — HERNÍ KONTRAKT (jak má hra fungovat, finální podoba)

> Tohle je definice hotové hry. Ne backlog, ne bugy — cílový stav. Každá věta je testovatelný slib hráči. Porušení kteréhokoli slibu = práce. Zdroj: ownerova vize (brain: master-loop, vision-ledger, game-canon) + konvence žánru (Travian-like). Kód je podřízený tomuto dokumentu, ne naopak.

## Co je Aurion
Férový, rychlý, dohratelný Travian-like pro jednoho i více hráčů: deterministické jádro (replaye, žádná skrytá matika), 3s tick = plnohodnotná seance za 15–20 minut, sezóna s koncem. Hloubka navíc oproti žánru: expedice → klíče → dungeony → gear, který reálně mění boj.

## Univerzální standard (platí pro KAŽDOU obrazovku, bez výjimky)
1. Vše klikatelné něco viditelně udělá. Mrtvá CTA neexistuje.
2. Každá akce se potvrdí okamžitě (pending stav), efekt dorazí max do 1 ticku.
3. Každé selhání řekne PROČ a CO DÁL („Velitel je na misi — vrátí se za ~2 min"). Tichý fail neexistuje.
4. Nic nelže: labely, kroky, ceny, odměny odpovídají realitě. Žádná interní ID v textech.
5. Hráč vždy ví, co dělat dál (taskmaster/next-action je vždy platný a proveditelný).
6. Kompletní CS i EN. Funguje na fresh i rozehraném světě, 1920×1080 i mobilu.
7. Postavené dominuje, prázdné je decentní — vesnice vypadá jako živé sídlo, ne staveniště duchů.

## Hráčova cesta (páteř — každý článek napájí další)
1. **VSTUP** (do 60 s): jméno + frakce → vlastní vesnice. Žádný anonymní guest dump.
2. **VESNICE**: klik na prázdný slot = postavit (cena, čas); klik na postavenou = upgrade (primární) / otevřít funkci (sekundární). Fronta staveb viditelná s časy. Suroviny plynou, sklad má smysl (warehouse/granary).
3. **MAPA**: klik na tile VŽDY otevře panel s kontextovými akcemi — nescoutnutý cizí: Scout (primární) + Útok naslepo (s varováním); scoutnutý NPC/rival: Raid (primární) + intel; vlastní: Otevřít vesnici. Pan/drag funguje, výběr je stabilní, přežije refresh. Terén i POI čitelné na první pohled.
4. **ARMÁDA**: výcvik jednotek s viditelnou cenou/časem; velitel s levelem a XP; workshop vyzbrojí vesničany na role-jednotky. Vše dosažitelné klikem z navigace.
5. **SCOUT→RAID smyčka** (core combat): vycvič zvěda → pošli → report s intel → Raid CTA přímo z reportu i mapy → bitva → report s kořistí + „co dál". Přehratelná bitva (replay).
6. **EXPEDICE**: síň → vyber → SPUSŤ → volby krok za krokem → odměna (XP, suroviny, KLÍČE). Expedice = hlavní zdroj klíčů od dungeonů. Nespustitelná expedice = porušení kontraktu.
7. **DUNGEON**: klíč → výprava do kobky → gear drop → nasadit → viditelně silnější v boji (bonus se PROJEVÍ v resolve, ne jen v čísle na obrazovce). Po vítězství jasný další cíl (těžší kobka / další klíč).
8. **VÝZKUM**: strom viditelný, Start research funguje, efekt po dokončení reálně platí a je vidět kde.
9. **TRH**: postavitelné tržiště → tvorba a přijímání nabídek → suroviny se reálně vymění.
10. **SEZÓNA**: cíle viditelné (žebříček, objectives), skóre roste za reálné akce, sezóna má konec a verdikt.

## Definice hotové mechaniky (všech 10 článků musí splnit všechny 4)
A) DOSAŽITELNÁ klikem z navigace (žádné schované vstupy). B) FUNKČNÍ end-to-end (celý řetěz projde klikáním). C) SROZUMITELNÁ (hráč ví, k čemu je a co z ní má — jedna věta v UI). D) POCTIVÁ (stavy, ceny, chyby dle univerzálního standardu).

## Co hra NENÍ (zakázáno, canon)
Web3/DAO/token/NFT; real-time multiplayer infrastruktura (současný svět se sdílenými guesty stačí); magie (label „odloženo" je poctivý); lore fikce; platby ve hře. Nové systémy mimo 10 článků páteře se nestaví.

## Akceptace celku
Hra je hotová, když playtester (a poté owner) projde KLIKÁNÍM celou páteř 1→10 na čerstvém světě bez jediného porušení kontraktu — dvakrát po sobě, EN i CS. To je jediný verdikt, který se počítá.
