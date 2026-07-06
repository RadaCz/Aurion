# Known Limitations — Open Alpha (v666)

Single source of truth for what is intentionally limited in this build. Portal
limitations panel and Closed Alpha Evidence Pack must stay consistent with this list.

**Build:** v666-open-alpha-candidate · **Status:** candidate · **Release mode:** alpha

## Player loops (automated PASS)

- **First hour** — build → train → scout → raid → claim rewards (quest chain depth ≥5)
- **Second loop** — NPC market trade + dungeon enter (one-click via player_flow)
- **Loot loop** — salvage + craft-from-shards (alpha demo hook for empty inventory)

## Wired but shallow (expected alpha behavior)

- **PvP** — basic resolver; no full matchmaking UI
- **DAO** — parameter vote only; no governance UI
- **Studio** — demo / payment-stub; no production Stripe
- **Telegram** — MVP parity; **web/play.html is primary**
- **Mafia** — extort/sabotage commands; limited counterplay UI
- **Hero / gear** — HERO_CREATE + equip/salvage/craft hooks; full catalog UI partial
- **Research** — RESEARCH_START wired; tech-tree UI not fully rendered
- **In-game barter market** — create/accept/list wired; not an on-chain NFT marketplace

## Hard boundaries (not in this build)

- No public launch — closed alpha for authorized testers only (not a finished product)
- No real token economy / P2E / cashout
- No NFT / on-chain marketplace / treasury
- No unbounded live AI in game truth path

## Phase B (human)

Human playtest packet: `reports/playtests/HUMAN_PLAYTEST_15MIN_V669.md` (v666: `reports/playtests/HUMAN_PLAYTEST_5P_V666.md`) — **awaiting testers**.

Tester reports → `reports/alpha_feedback/` · P0/P1 → `reports/ALPHA_REGRESSION_LEDGER.md`
