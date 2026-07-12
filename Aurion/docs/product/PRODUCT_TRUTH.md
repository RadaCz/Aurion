# Aurion Product Truth

> **Covers:** the current player-product truth — phase, goal, product hierarchy, canonical
> client, and what's explicitly in/out of scope right now. If older MVP/GDD/archive docs
> disagree, this file wins for current game UX decisions.

## Current phase

Aurion is currently in:

```text
VS1_TRAVIAN_CORE_FEEL
```

Not public release. Not full MVP organism. Not DAO/P2E. Not Studio production.

## Current goal

A player opens:

`aurion_web/play.html`

and understands the first strategy loop without external explanation:

**Village/Fields → build → queue → resources → train → map → scout/raid → report/replay → reward → next task**

## Current product hierarchy

| Layer | Meaning | Current status |
|-------|---------|----------------|
| **MVP Core Baseline** | Deterministic tick/build/train/attack/report engine | implemented — keep green |
| **Golden Loop** | One automated proof of build→train→scout/raid→report | contract mostly green — UX still hardening |
| **VS1 / Vertical Slice** | First 15–60 min of player-facing game | partial |
| **Travian Core Feel** | Clear village/fields/resource/task UX | **current priority** |
| **Human Playtest** | 5–10 minute real human clarity | not passed |
| **Public/Beta** | Internet deploy, real testers, Stripe/Telegram | deferred |
| **Full Aurion Organism** | Game + Studio + Portal + DAO/Oracle/Studio | long-term vision |

## So: golden loop or MVP?

| Term | What it means now |
|------|-------------------|
| **MVP Core Baseline** | Technical engine minimum — maintain, do not confuse with roadmap |
| **Golden Loop** | Automated proof gate inside VS1 — not the whole product |
| **VS1 / Travian Core Feel** | **What we build today** — player-facing slice + clarity |

**Short answer:** We ship **VS1 Travian Core Feel**. Golden Loop is a required gate. MVP Core is baseline only.

## Current canonical client

- `aurion_web/play.html` + `aurion_web/js/*.js`
- Game API: `clients/game_api/service.py`
- Launch: `AURION.cmd play` → single origin `:8080`

Legacy clients (`web_ui`, Telegram twin) are **not** product truth.

## What not to work on now

- DAO / P2E / token / NFT / wallet
- Public deploy / Stripe / friend handoff at scale
- Studio billing production
- New major systems (alliances UI depth, market expansion, etc.)
- More proof/audit dashboards for players

## What to work on now

1. Victory/defeat truth — overlay only on real combat victory
2. Single primary CTA — no competing chips/modals
3. CSS authority — one rule per shell layer
4. Field/village view readability — ring shows level/production
5. Reports as gameplay copy — not forensic “proof” language
6. Map always shows meaningful state — skeleton while loading
7. Army unlocks progressively — soft-lock until Barracks relevant
8. Taskmaster remains the player guide

## Document chain (read in order)

1. [PRODUCT_TRUTH.md](PRODUCT_TRUTH.md) ← you are here
2. [CURRENT_SCOPE.md](CURRENT_SCOPE.md) — in/out scope
3. [ROADMAP.md](ROADMAP.md) — nearest execution order
4. [TRAVIAN_CORE_FEEL_GATE.md](TRAVIAN_CORE_FEEL_GATE.md) — UX quality bar
5. [GOLDEN_LOOP_CONTRACT.md](GOLDEN_LOOP_CONTRACT.md) — automated loop vs product
