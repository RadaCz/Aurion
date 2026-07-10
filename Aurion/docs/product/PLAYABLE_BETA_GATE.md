# Playable Beta Gate — human handoff criteria

> **Current status (2026-07-10):** UNBLOCKED — `TRAVIAN_CORE_FEEL_GATE` = PASS (v708, solo + autoplayer). The remaining gap is running P1–P7 with real humans; the tester brief is ready.

> **Purpose:** Objective PASS/FAIL before giving Aurion to 5 friends.  
> **Automated (static):** `tests/test_playable_beta_gate_v1.py` (P1–P7 wiring + optional live API)  
> **Automated (browser):** `tests/test_open_beta_browser_gate_v1.py` + `tools/open_beta_browser_gate_v1.py` (P1–P6 + v690 Playwright)  
> **Human brief:** `reports/playtests/GIVE_TO_FRIENDS.md`

Last updated: 2026-06-28

---

## Gate matrix

| ID | Criterion | Pass when | Fail when |
|----|-----------|-----------|-----------|
| **P1** | Launch | `AURION.cmd play` → `play.html?onboard=1` loads; guest session starts; `/api/health` 200 in <3s locally | 502, blank boot, no `player_id` |
| **P2** | First-time clarity | Onboard overlay `#onboardOverlay` within 5s of village spawn (first visit or `?onboard=1`) | Tester stares at empty HUD with no CTA |
| **P3** | 15-min golden loop | Without external docs: village → build farm → train → scout → report → claim quest | Any step silently rejects or no enabled action |
| **P4** | Village game feel | Fields view: `landscape-backdrop` + `field-art` SVG slots (not wireframe `+` circles) | Abstract admin grid only |
| **P5** | Map readable | Coords on hover; home marker; scout/raid CTA on recommended tile | Flat grid, no coords |
| **P6** | No blocking bugs | Quest claim, build start, army send all surface toast on reject | Freeze, silent reject, dead buttons |
| **P7** | Tester package | `GIVE_TO_FRIENDS.md` exists with URL, 15-min script, feedback checklist | Facilitator improvises instructions |

---

## Verdict rules

| Verdict | Condition |
|---------|-----------|
| **PLAYABLE_BETA_PASS** | Static P1–P7 green + `OPEN_BETA_BROWSER_PASS` + optional human P7 fun score |
| **PLAYABLE_BETA_NEEDS_POLISH** | Automated pass; human P1 only (confusion, not blockers) |
| **PLAYABLE_BETA_BLOCKED** | Any P0 human blocker OR static P1–P6 fail OR Playwright gate fail |

---

## Readiness estimate (honest, v706)

| Layer | Verdict | Notes |
|-------|---------|-------|
| Automated golden path | strong | Pytest + browser gates green |
| Human clarity | partial | v706.1 P0 code landed; playtest not signed off |
| Travian Core Feel | NEEDS_POLISH | See [TRAVIAN_CORE_FEEL_GATE.md](TRAVIAN_CORE_FEEL_GATE.md) |
| **Player-ready for friends** | **blocked** | Until Travian Core Feel P0 human pass |

---

## Commands

```powershell
cd Aurion
AURION.cmd play                    # opens play.html?onboard=1
python -m tools.run_dev_tests_v1   # includes playable beta gate
python -m pytest tests/test_playable_beta_gate_v1.py -q
python -m tools.open_beta_browser_gate_v1 --screenshot
python -m pytest tests/test_open_beta_browser_gate_v1.py -q --run-ui
```

---

## Related

- [IMPLEMENTATION_TODO_v8.md](IMPLEMENTATION_TODO_v8.md) — game feel tasks
- [HUMAN_PLAYTEST_15MIN_V669.md](../../reports/playtests/HUMAN_PLAYTEST_15MIN_V669.md) — facilitator checklist
- [CURRENT_SCOPE.md](CURRENT_SCOPE.md) — product scope
