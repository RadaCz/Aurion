# Open Beta Scope Freeze (Patch 776 — archival)

> **Current build truth:** v663-open-alpha-rebaseline. This document describes the
> Open Beta 1 scope freeze from Patch 776. Treat it as historical scope policy;
> operational status is in `reports/V663_RELEASE_REBASELINE.md`.

What is in Open Beta 1, and what is explicitly out.

## In scope (Open Beta 1)
- Game core loop: village, resources, build queue, research, crafting, hero,
  gear squads, PvE dungeon, basic PvP, map expansion, export proof.
- Studio demo mode: catalog, order, demo artifact, receipt, proof, admin queue.
- Portal proof hub: unified status, evidence dashboard, known limitations.
- Telegram MVP client at parity with the web client.
- Tester onboarding: runbook, tester guides, feedback intake, reset.

## Out of scope (intentionally NOT in Open Beta 1)
- Token economy, real payments, marketplace, NFT.
- Public DAO with money / on-chain governance.
- Unbounded AI / Guardian autonomy or self-patching.
- Real Studio production delivery.
- PvP matchmaking, DAO governance UI, deep Hero/Mafia/Research systems.

## Freeze rule
From the Open Beta RC onward, only P0/P1 fixes land. Every P0/P1 fix needs a
regression test in `reports/ALPHA_REGRESSION_LEDGER.md`.

See `reports/KNOWN_LIMITATIONS_ALPHA.md` for the single source of truth on limits.
