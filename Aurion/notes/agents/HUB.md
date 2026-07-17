<!-- MIRROR — auto-copied from .agents/fable/HUB.md — DO NOT EDIT HERE, edit the source. This mirror is regenerated at the end of every round. -->
<!-- Source of truth: Aurion/.agents/fable/HUB.md (gitignored) -->

- 2026-07-17 · CONTRACT checkpoint 4 · 2d4fa3e..0e042e4 · Iterace 2 re-walk (4 fixy CONFIRMED); CONTRACT-8 Act-1-unlock při rezoluci (lag 0) + CONTRACT-9a market accept na živou routu; další: CONTRACT-9b trader self-heal.
- 2026-07-17 · CONTRACT-9b · d81c419 · Trh obchoduje klikem: expiry-aware re-seed + trader záznamy pod lockem (tick clobber), OPEN listing bez mrtvých nabídek.
- 2026-07-17 · CONTRACT-10 · 8b0c923 · Výběr tile přežije refresh (persist+restore FSM, tab restore v bootu); klik-důkaz na :8080.
- 2026-07-17 · CONTRACT checkpoint 5 · iterace 3: C8 CONFIRMED, C9b still broken (own-offer UX), C10 partial; nový top blokátor = degradace status endpointu + restart maže svět (CONTRACT-11).
- 2026-07-17 · CONTRACT-11a+b · a893274 · Status IO O(n)→O(1) (2.1s→0.32s na 2433 reportech) + svět přežívá restart launcheru (klik-důkaz tick 71→77).
- 2026-07-17 · CONTRACT checkpoint 6 · iterace 4: poprvé všech 10 článků na jednom světě; 11a/11b/10/S4 CONFIRMED; nové blokátory M1 (trh nepostavitelný) + V1 (neviditelný overlay po výhře).
- 2026-07-17 · CONTRACT checkpoint 7 · iterace 5: 9/10 článků A/B/C PASS, dungeon poprvé vyhrán, trh plně funkční; nový systémový blokátor FF1 (stav flip-flop mezi čteními) + R1 výzkum.
