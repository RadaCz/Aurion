<!-- MIRROR — auto-copied from .agents/fable/ARCHITECTURE_MAP.md — DO NOT EDIT HERE, edit the source. This mirror is regenerated at the end of every round. -->
<!-- Source of truth: Aurion/.agents/fable/ARCHITECTURE_MAP.md (gitignored) -->

# ARCHITECTURE_MAP — AURION as an autonomous harness sees it (2026-07-14)

> **Owner directive:** produce, as the 4-agent harness, (1) folder structure, (2) architecture
> description, (3) problem areas, (4) improved code, (5) final optimized version. This map
> captures 1-3 + a plan for 4-5. Agent-private (`.agents/fable/`, gitignored) — synthesis for
> future me / other agents, not for public docs. DEV_MAP.md remains the developer-facing SSOT.

## 0. What AURION is (in one paragraph)

Deterministic-core game engine with three surfaces around it:
- **Game** (Travian-like village + map + army + expedition), single writer per tick, byte-identical replays.
- **Studio** (SaaS order → demo → payment → full bundle), file-based, deterministic adapter chain.
- **Ops surface** (status/proofs/governance) for reviewers, not players.

The engine is small and slow-moving (`aurion_core/` = 33 files, 80 KB). Almost everything is written on top of it — 149 files in `game/mvp/`, 2.28 MB of Python. That imbalance is the shape of every risk this document names.

## 1. Folder structure — what's actually in the tree

| Area | Files | Size | Role |
|---|---:|---:|---|
| `aurion_core/` | 33 | 80 KB | Locked core — deterministic primitives (canonical_json, path_policy, guard_repo_write). Frozen: bugfix only if its own tests break. |
| `game/mvp/` | 149 | 2.28 MB | Game engine. Two monoliths inside: `tick_runner.py` (742 KB, ~13.7k lines) + `status_cli.py` (104 KB, ~2k lines). Everything else is per-mechanic modules. |
| `game/gear/` | 10 | 60 KB | Hero + squad gear systems (Round 2 D2 bridge lives here). |
| `game/alpha/` | 5 | 120 KB | Expeditions, dungeons, heroes — alpha-level features. |
| `game/content/` | 67 | 280 KB | JSON content SSOT (units, gear, buildings, expedition nodes, drop tables). |
| `game/config/` | 10 | 30 KB | Ruleset knobs (balance, factions, research tree, item registry). |
| `game/contracts/` | 15 | 50 KB | Frozen contracts — hashed into goldens. Change = golden rebaseline. |
| `game/golden/` | 4 | 30 KB | Byte-identity baselines (`baseline_v1..v4.json`). |
| `clients/game_api/` | 28 | 770 KB | HTTP surface. `service.py` alone is 662 KB (~12.7k lines) — the second monolith. |
| `clients/game_api/web_ui/` | 43 | 1.4 MB | Legacy game client (maintenance-only per CLAUDE.md). |
| `clients/telegram_mini_app/` | 37 | 1.2 MB | Legacy Telegram twin (maintenance-only). |
| `aurion_web/` | 145 | 1.4 MB | **Canonical player UI**. `play.html` + `js/*.js` + `i18n/`. |
| `aurion_web/js/` | 56 | 660 KB | Client JS — 56 modules, largest are village.js / army.js / expedition.js / squad_workshop.js. |
| `aurion_web/i18n/` | 2 | 160 KB | EN SSOT + CS mirror. 1615 keys in EN. |
| `studio/` | 71 | 450 KB | SaaS pipeline. E2E deterministic, Stripe TEST/stub adapters shipped, live runbook `docs/ops/STUDIO_LIVE_IN_10_MIN.md`. |
| `tools/` | 344 | 2.53 MB | Gate tools + one-shot scripts + helpers. Named-mistake territory — most sprawl lives here. |
| `tests/` | 1298 | 3.40 MB | The crown jewel. Every closed decision is encoded here as a guard. |
| `docs/` | 213 | 450 KB | Product truth (`PRODUCT_TRUTH.md`, `CURRENT_SCOPE.md`, `STATUS.md`), ops runbooks, historical archives. |

**Ratio check:** tests (3.4 MB) > engine (2.28 MB) > tools (2.53 MB) > clients (2.7 MB). Tests dominate the tree — every mistake is expensively remembered.

## 2. Architecture description — data flow through one player action

```
[player click in aurion_web/play.html]
        │
        ▼
[js/api.js] apiPost /api/game/quick/build?building=…
        │
        ▼
[clients/game_api/service.py] handler at :3xxx
        │  (12.7k-line monolith; per-route dispatch — new routes = new files, monolith gets only dispatch hook)
        ▼
[game/client_writer.py] write_command → commands/tick_N.jsonl
        │  (single writer per tick)
        ▼
[game/mvp/tick_runner.py] run_tick reads commands, dispatches per ctype
        │  (13.7k-line monolith — new mechanics = new modules, monolith gets only dispatch hook)
        ▼
[per-mechanic module in game/mvp/*.py or game/gear/*.py]
        │  BUILD → economy_costs.build_cost() gate → villages.json write
        │  TRAIN → unit_economy.unit_train_cost() gate → queue append
        │  ATTACK → hero_gear_battle_bridge_v1 (Round 2) composes modifiers → battle_v1.resolve_battle_v1 →
        │           writes reports/battle_*.json + replays/replay_*.json
        │  EQUIP_GEAR → hero_gear_state_v1 → inventory.json write
        ▼
[game/mvp/status_cli.py] read_status_summary reads all state files → single status payload
        │  (2k-line monolith — one status object per fetch)
        ▼
[/api/game/state response back to client]
        │
        ▼
[aurion_web/js/shell.js:318] setInterval(refresh, 6s) → apiGet /api/game/state
        │
        ▼
[js/village.js renderVillage(), army.js renderArmy(), etc.] rebuild DOM from status
        │
        ▼
[player sees new state]
```

**Deterministic contracts across the chain:**
- Every write goes through `write_command` — no direct file mutation.
- Every tick reads a stable command list, in stable order, and writes byte-identical state.
- Every status payload is derivable from state files at a given tick.
- Every battle produces a replay that re-runs to the same numbers (`golden_v4.json` = combined hash of contract + content + config + engine version).

## 3. Problem areas — verified this session

### 3.1 Monoliths (named mistake #4 in CLAUDE.md)
- `tick_runner.py` (742 KB / 13.7k lines) is the command dispatcher. Any new command adds another `if ctype == "X":` branch. Owner rule: new mechanics land in new modules; the monolith gets only the dispatch hook.
- `service.py` (662 KB / 12.7k lines) is the HTTP route dispatcher. Same discipline.
- `status_cli.py` (104 KB / 2k lines) is a single fetch-all-state function. Every UI panel reads it. Grows with every new surface.

**Why they can't be broken up cheaply:** every test in `tests/` (1298 files) implicitly assumes the current shape. A big refactor risks a huge test-count regression. Kept as-is — new code goes elsewhere.

### 3.2 Content-catalog cross-reference drift (this session's finding)
Data files reference each other by string. Nothing statically checks these references. This session found and fixed **one real bug**:
- `gear_v1.json.rarities` was missing `legendary` + `mythic` while drop tables + templates already used them → UI/reports would render default styling for the highest-value drops (fixed `017594c`, guard `test_d2_end_to_end_gear_content_v1`).

Latent (harmless today, but same class):
- `counters_v1.json` defines `anti_wall`, `anti_defense_structures` rules; no unit ever carries the `wall` / `defense_structures` defender tag → 2 dead counter rules.
- `economy_costs.BASE` had 7 entries for buildings not in the catalog (academy, armory, market_hall, rally_point, smelter, tannery, watchtower). Only armory cleaned up this session (`f0eabad`) — others behind `buildings_d_enabled` flag or future intent.
- `game_contract_v0.json` has stale `armory` upgrade_cost + old build durations (`3+lvl`, pre-Round-3 rebase). Frozen contract = a full regen would push golden hash drift.

### 3.3 Tools sprawl (named mistake #3)
344 tools, most are one-shot proof / gate scripts. Test suite locks the tool set (aggregators import leaf gates). Cannot mass-delete; per-file cleanup = one vertical slice each.

### 3.4 Legacy files still on disk
- `aurion_web/en.js` + `aurion_web/cs.js` top-level: no HTML loads them (`i18n/en.js` is the live path). Dead. Leaving per CLAUDE.md #3 discipline (removal = vertical slice with proof).
- `clients/game_api/web_ui/` + `clients/telegram_mini_app/`: maintenance-only twins. Owner-known.
- `status_cli.py` armory recommendation objects: emit `target: "armory"` in API response; no client consumes. Dead API surface, kept for now.

### 3.5 Perf (Track-B measurement, unchanged since Round 3)
- `shell.js:318` setInterval(refresh, 6s) — correct cadence.
- `coach.js:234` setInterval(renderTickPulse, 1s) — touches only the tick chip, harmless.
- `village.js renderVillage()` — called ~5×/10s of village-tab time (measurement in Round 3 perf audit). Not a leak but a de-dup opportunity for a hash-guard slice.
- SVG map is heavy — screenshots time out (named mistake #8). DOM assertions are the correctness check, `zoom` on a region if a picture is required.

### 3.6 Test fragility (Round-3 fallout class)
Round-3 economy rebase surfaced 9 tests that had stale setup assumptions (militia is free; farm Lv1 finalises in 4 ticks). Pattern: fixtures top up only `food`, or `w.tick(fixed_number)` instead of polling for completion. Fixed inline in `e31f872` + `fac032a`; **rule going forward:** any test that TRAINs after `_tick(N)` should top-up all four resources; any test that builds should poll for completion, not fixed N.

## 4. Improved code (this session's slices, most recent first)

| Commit | Slice | Type |
|---|---|---|
| `13c3e4c` | DEV_MAP.md add hero-gear bridge + visibility-of-depth badge entries | docs |
| `f0eabad` | Remove armory dead BASE entry from economy_costs | cleanup |
| `017594c` | Gear rarities legendary/mythic + D2 end-to-end content guards | content bug + guard |
| `fac032a` | Happy-path e2e + tool defence against Round-3 economy | fixture fix |
| `d47d0d5` | TEST_MANIFEST regenerate | chore |
| `e31f872` | 9 test fixtures adapted to Round-3 economy | fixture fix |
| `3e9f795` | 3 UI direction mockups (A/B/C) + overview | design |
| `a886b82` | Armory ghost building CUT | catalog |
| `8dd4b71` | Steepen build cost + duration curve | balance |
| `d4ba8df` | Unit costs friction rebase | balance |

Every commit carries a DECISIONS.md entry when it locked a decision (armory CUT, cost curve, unit costs, D2 wire, rarities table, etc.). No history rewrite, no golden deletion, no test deletion — all corrections shipped as new commits.

## 5. Final optimized version — what "polished commercial strategy game" needs next (owner-only gates)

The autonomous work is not the bottleneck. Three owner-only actions unlock the next wave:

1. **Pick UI direction A / B / C** (`reports/ui_direction/index.html`) — implementation skin lands as `--ds-*` token edits in `aurion-design-system.css`, no `play.html` rewrite. Estimated 1 session once picked.

2. **10-minute over-the-shoulder playtest** with the Round-3 friction. Report where the tester stalls > 60 s. Feeds the next tuning slice (unit costs / build curve / rout factor). Cannot be automated — real human decision-signal.

3. **Studio LIVE per `docs/ops/STUDIO_LIVE_IN_10_MIN.md`** — 6-step runbook. Owner-only because Stripe LIVE keys + DNS/TLS + support inbox are physical actions.

Everything else in the tree is either done, decided-and-cut, or waiting for one of these three. Further autonomous slices carry diminishing returns: each new commit risks regressing something more than it improves it.

**Suggested next-round scope (when owner unblocks):**
- After UI pick: implement token skin + before/after screenshots (real UI polish pass).
- After playtest: another balance dial based on where the tester stalled.
- After Studio LIVE: nothing — Studio is a product, not a codebase problem.

## References

- CLAUDE.md — operating philosophy, named mistakes, quality bars.
- OPERATOR_MANUAL.md — how to think (verification, self-attack, communication).
- LOOP-STATE.md — audit-loop record.
- DECISIONS.md — closed decisions + authority maps (D1A/D1B/D1 for expedition/gear/combat).
- FINAL_REPORT.md / FINAL_REPORT_2.md / FINAL_REPORT_3.md — round-by-round outputs.
- DEV_MAP.md — developer-facing "where does X live" table (updated `13c3e4c`).
- MASTER_PLAN.md — historical Owner vision (Game 1.0 / Studio 1.0 / D2/D3 gates).
