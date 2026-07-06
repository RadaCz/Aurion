# STATE

- **branch:** master @ e194424 + D2 worktree (uncommitted)
- **baseline:** D1.3.x closed (`e194424`)
- **task:** D2 HERO GEAR PLAYER LOOP — partial, not done

## Verdict (2026-07-04)

Backend direction **good**; D2 **incomplete** vs original done bar.

### Landed (uncommitted)

| area | artifact | status |
|------|----------|--------|
| equip authority | `hero_gear_state_v1.py` | ✓ |
| combat | `hero_gear_combat_v1.py` — cap 50%, fail-closed affix, canonical filter | partial |
| projection | `hero_gear_projection_v1.py` — salvage_token/yield, rng_stats | partial |
| economy recovery | `hero_gear_economy_v1.py` + salvage `salvage_pending` in tick_runner | salvage only |
| dungeon hook | `dungeon_raid.py` | ✓ |
| tick_runner | inventory-first SALVAGE; legacy `heroes_inventory_legacy` adapter | ✓ |
| UI | `gear_panel.js` — delegated actions, salvage confirm; en/cs keys | partial |
| tests | 6 files, **16 passed** | partial |
| browser gate | `d2_gear_browser_gate_v1.py` | 390×844 only |

### Open blockers (P0)

1. ~~XSS onclick~~ → fixed + `test_gear_panel_xss_safe_v1.py`
2. ~~Dual authority~~ → fixed + `test_hero_gear_dual_authority_v1.py`
3. Crash recovery — salvage pending ✓; **craft pending**; full failure matrix incomplete
4. Combat hardening — cap/fail-closed in; **matrix tests** (foreign/salvaged/cap/replay) pending
5. No-gear parity — essence only; **full replay bytes** pending
6. Projection — yield added; **player-scope isolation test** pending
7. UI — confirm added; **polish/empty states/3 VP** pending
8. Browser — **1280×800 / 360×800** + interaction matrix pending
9. Review — not started

## Constraints

- Do **not** commit yet
- Exclude owner hunks from D2 commits
- Depth gates must stay green
