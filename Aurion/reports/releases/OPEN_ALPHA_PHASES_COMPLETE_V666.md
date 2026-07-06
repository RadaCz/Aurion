# Open Alpha — Phases A→G Complete (v666)

**Date:** 2026-06-25  
**Build:** v666-open-alpha-candidate  
**Verdict:** OPEN_ALPHA_PHASES_AUTOMATED_COMPLETE

## Phase summary

| Phase | Scope | Verdict | Golden |
|-------|--------|---------|--------|
| A | v663 release rebaseline + forbidden patterns | PASS | unchanged |
| B | Human playtest 5×15 min | **READY** (`PHASE_B_READINESS_READY`; awaiting testers) | n/a |
| C | First session clarity (play.html) | PASS | unchanged |
| D | Second loop (market NPC + dungeon one-click) | SECOND_LOOP_READY | unchanged |
| E | Loot loop (salvage + craft one-click) | LOOT_LOOP_READY | unchanged |
| F | GDD gap tests (hero/gear/mafia/loot) | PASS | n/a |
| G | Route extraction (market read/api/session + quick/player_flow) | PASS | unchanged |

## Automated gates (2026-06-25)

```powershell
python -m pytest -n auto -q
python -m tools.phase_b_readiness_gate_v1
python -m tools.game_api_curl_smoke_contract_v1
python -m tools.play_html_golden_loop_gate_v1
python -m tools.release_candidate_gate_v1
python -m tools.deep_progression_autoplayer_v1 --steps 120
python -m tools.second_loop_autoplayer_v1
```

Expected: full suite green (1 skip: openssl), golden loop PASS, RC gate PASS locally.

**Verified 2026-06-25:** `2314 passed, 1 skipped` · `AURION_RELEASE_CANDIDATE_PASS` · `PLAY_HTML_GOLDEN_LOOP_PASS` · `PHASE_B_READINESS_READY` · `SMOKE_CONTRACT PASS`

## Phase G routes extracted

| Module | Routes |
|--------|--------|
| `quick_actions_route.py` | `/api/game/quick/*` incl. market/dungeon/salvage/craft |
| `player_flow_route.py` | `GET /api/game/player_flow` |
| `market_read_route.py` | `GET /api/game/market/{offers,locks}` |
| `market_api_route.py` | `GET /api/game/market/{create_offer,list_offers,accept_offer}` |
| `market_session_route.py` | `POST /api/game/market/{create,accept}` |

## Known remaining (not blockers for alpha candidate)

- Phase B human fun/UX truth (requires real testers)
- Public HTTPS deploy + Stripe sandbox (owner secrets/host)
- Further service.py monolith cuts (alliance, session, dev routes)

## Canonical entrypoints

- `AURION.cmd verify` — gates
- `AURION.cmd play` — canonical player
- `AURION.cmd portal` — portal
