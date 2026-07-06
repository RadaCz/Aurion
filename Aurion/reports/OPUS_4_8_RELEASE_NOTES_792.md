# Aurion — Opus 4.8 Closed Alpha Release Notes (Patch 792)

A consolidation release. The goal was not "more features" but a first closed
product build a human outside the project can open and understand, with
verifiable proofs at every step.

## What works
- **Game**: a readable first session — village economy (resources, production,
  storage caps), build queue with finish ticks, research progression, crafting,
  hero, gear squads, PvE dungeon reports, basic PvP, map expansion with guidance,
  and content-addressed export proofs. State survives a server restart.
- **Studio**: catalog → order → demo artifact → receipt with a verifiable hash →
  admin queue. Nonsense orders are rejected with a clear reason.
- **Portal / Cockpit**: a unified entry point, proof hub, evidence dashboard,
  no dead links, and a single "unified product" gate.
- **Telegram**: an MVP client at feature parity with the web build.

## Experimental / shallow (wired but not deep)
- PvP (basic resolver, no matchmaking), DAO (basic param vote, no governance UI),
  Hero / Mafia / Research (wired, shallow). These are documented, not hidden.

## Not included (intentionally)
- No token economy, no real payments, no marketplace, no NFT.
- No public DAO with money, no unbounded AI autonomy, no public launch.
- **No financial promises** — no profit, income, or guaranteed rewards.

## How to test
1. `python -m pytest -n auto` — should be green (0 failed, 0 skipped).
2. `RUN_OPEN_BETA_CANDIDATE_GATE.cmd` — should print OPEN_BETA_CANDIDATE_PASS.
3. Start the three servers, open the Portal (7070), follow
   `reports/GAME_MANUAL_TESTER_SCENARIO_729.md` and the Studio/Telegram scenarios.
4. File feedback into `reports/alpha_feedback/` (schema in that folder).

## Known limitations
See `reports/KNOWN_LIMITATIONS_ALPHA.md` — the single source of truth.

## Safety & privacy
Local demo only, no real payments, no production user data. See
`reports/DATA_PRIVACY_NOTE_780.md`.
