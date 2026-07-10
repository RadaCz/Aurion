# Aurion — Current Scope (authoritative)

> **Current phase:** **VS1_TRAVIAN_CORE_FEEL**  
> This file defines scope. For the short current product truth, read [PRODUCT_TRUTH.md](PRODUCT_TRUTH.md).  
> **Version line:** must match `VERSION.txt` (not frozen historical v666)  
> **Supersedes for scope only:** root `MVP_1_0_LOCK.md`, scattered “100% Studio” claims — see [archive notes](#historical-documents)

Last updated: 2026-06-30 (v708 — VS1 combat-first, docs aligned)

---

## Player UI policy (v708)

| Decision | Value |
|----------|-------|
| **Canonical client** | `aurion_web/play.html` only |
| **Default village renderer** | Illustrated **18-slot field ring** + interior platform |
| **North star** | Travian core feel (village→map→raid→report) + moat (tactics, replay, dungeon) |
| **Vertical Slice mode** | `tutorial_vs1` at `beta/start` — combat-first; research/mafia unhide progressively |
| **Public beta** | Deferred — solo self-play + autoplayers until owner opts in (`docs/ops/LIVE_BETA_OPS.md`) |

---

## Readiness (honest, v708)

| Layer | % | Notes |
|-------|---|-------|
| Engine / tick | ~85 | Golden loop proven |
| Backend→UI wiring | ~82 | Day-7 surfaces wired v708 (marches, market, filters) |
| Travian core feel | ~78 | TCF gate PASS on solo + autoplayer; not 20yr Travian polish |
| VS1 vertical slice | ~80 | Combat-first quest chain, tactics modal, replay scene |
| Mid-game (alliance/CP) | ~35 | Deferred post-VS1 fun proof |
| Commercial / Studio | ~35 | Demo only |

---

## What is live today

| Surface | Canonical path | Notes |
|---------|----------------|-------|
| **Portal** | `aurion_web/index.html`, `onboard.html` | Landing + guest/account onboarding stub (8.2) |
| **Player UI** | `aurion_web/play.html` + `js/*.js` | Modular shell V0–V8b; Travian game shell + onboard overlay; **not** `clients/game_api/web_ui` (legacy twin) |
| **Launch (Windows)** | `AURION.cmd play` → `tools/play_launcher_v1.py` | Single origin `:8080`; kills stale 502 proxy |
| **Game API** | `clients/game_api/service.py` | Truth via tick + commands |
| **Studio** | `/studio/` on same origin | Guest continue chip via `localStorage` + `aurion_guest` cookie (8.5) |
| **Telegram** | `clients/telegram_mini_app/` | Secondary twin; not the UX reference |

---

## In current VS1 / closed alpha candidate (player-facing)

- One village, tick-based economy, build/train queues
- Map, scout, raid, dungeons (demo world config)
- Quest rail, player flow, reports / last action report
- Canonical play client: village-first shell, attention rails, `/api/game/ui/home` + `/api/game/ui/world`
- Human playtest packet: `reports/playtests/HUMAN_PLAYTEST_15MIN_V669.md` (2.6 prep ✅ — run when ready)
- **Playable beta gate:** [PLAYABLE_BETA_GATE.md](PLAYABLE_BETA_GATE.md) — P1–P7 before friend handoff; tester brief: `reports/playtests/GIVE_TO_FRIENDS.md`
- Guest funnel: `/onboard.html` → `/play.html?onboard=1` (5-step onboard overlay + first-day checklist + sessionStorage funnel, Phase 8.3 / v8b)
- i18n term glossary: [I18N_GLOSSARY.md](I18N_GLOSSARY.md)
- Execution roadmap: [ROADMAP.md](ROADMAP.md)
- Test lanes (v2): [TEST_STRATEGY.md](TEST_STRATEGY.md)
- GDD v2 alignment: [GDD_ALIGNMENT.md](GDD_ALIGNMENT.md)
- Backend↔UI gap audit: [BACKEND_FRONTEND_GAP.md](BACKEND_FRONTEND_GAP.md) (~82% wired)
- **Vertical Slice north star:** [VERTICAL_SLICE_1_0.md](../VERTICAL_SLICE_1_0.md) · combat spec: [COMBAT_TACTICS_SPEC.md](COMBAT_TACTICS_SPEC.md)
- Implementation queue: [IMPLEMENTATION_TODO_v11.md](IMPLEMENTATION_TODO_v11.md) · [v10](IMPLEMENTATION_TODO_v10.md) · [v9](IMPLEMENTATION_TODO_v9.md) · [v8](IMPLEMENTATION_TODO_v8.md) · [v7](IMPLEMENTATION_TODO_v7.md) · [v6](IMPLEMENTATION_TODO_v6.md) · [v5](IMPLEMENTATION_TODO_v5.md) · [v4](IMPLEMENTATION_TODO_v4.md) · [v3](IMPLEMENTATION_TODO_v3.md) · [v2](IMPLEMENTATION_TODO_v2.md) · [v1](IMPLEMENTATION_TODO.md)

---

## Explicitly deferred (not current product promises)

| Area | State |
|------|--------|
| **DAO / on-chain / P2E / wallet** | Code paths may exist for gates; **not** MVP player promise |
| **Alliances / mafia (full)** | Partial surfaces; not launch scope |
| **Studio production billing** | Demo order flow only |
| **n8n orchestration** | Integration sketch / ops; not player path |
| **Real art pass** | v701 SVG upgrade done; production art team still deferred |
| **Legacy web_ui monolith** | Maintenance-only; default test server uses `aurion_web` |

---

## After VS1 ship (Phase 7 — products)

| Product | When | Scope |
|---------|------|-------|
| Game public beta | VS1 green + deploy URL | `AURION verify release` |
| Studio SaaS | +1–2 months | Phase 5.3 shared auth, billing |
| Portal | parallel | `/` funnel polish |
| DAO / P2E | post closed alpha | code exists; not promised |

---

## Documentation map (read this, not six “start here” files)

1. **[../../README.md](../../README.md)** — first success (`play`, `verify`)
2. **[../README.md](../README.md)** — full doc index
3. **[../STATUS.md](../STATUS.md)** — what works *now* (short, current)
4. **This file** — scope arguments

Historical v666 open-alpha evidence: `reports/releases/OPEN_ALPHA_PHASES_COMPLETE_V666.md` (archived milestone, not current version).

---

## Historical documents

| Document | Label |
|----------|--------|
| `docs/MVP.md` | CANON gameplay baseline; some counts outdated vs code |
| `MVP_1_0_LOCK.md` | **SUPERSEDED** for Studio “100%” — see Studio row above |
| `KNOWN_LIMITATIONS_ALPHA.md` | **PARTIAL** — v666 alpha wording; merge with STATUS |
| `ARCHITECTURE.md` | **PARTIAL** — includes future P2E; see deferred table |
| `docs/V8*` … `docs/V36*` | **ARCHIVED** → `docs/archive/development-v8-v36/` |
| `V*_AGENT_REPORT.md` at root | **ARCHIVE** — forensic only |

---

## Test interpretation

- Green pytest = contracts + gates pass, **not** “all docs are current”
- Version/doc guards: `tests/test_version_truth.py`, `tests/test_docs_current_version.py`
- v666 evidence tests: `tests/test_docs_truth_v666_archive.py` (historical reports only)
