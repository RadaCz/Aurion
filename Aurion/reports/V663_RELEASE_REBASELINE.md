# V663 Release Rebaseline

**Build ID:** `v663-open-alpha-rebaseline`  
**Version:** `v663`  
**Date:** 2026-06-25  
**Status:** Open Alpha candidate (not full production release)  
**Release mode:** alpha  
**Source:** Aurion working tree after v662.1 stabilization + hygiene fixes

---

## Single source of truth

| Field | Value |
|-------|-------|
| `AURION_BUILD_ID` | `v663-open-alpha-rebaseline` |
| `VERSION.txt` | `v663` |
| `AURION_STATUS.md` | Last update: v663 |
| `STATUS` | candidate |
| `PUBLIC_MODE` | off by default |
| `TOKEN_MODE` | off |
| `P2E_MODE` | off |

Historical Patch 700–800 reports in `reports/` are **archival** unless regenerated from the current tree.

---

## Included in this build

- Deterministic Core (`aurion_core`)
- Game first-hour browser loop (`/play.html` + player_flow + quest chain)
- Studio demo flow (simulated payments only)
- Portal (unified entry)
- Telegram MVP / parity (basic; web is primary test client)
- Strong test/gate tooling

---

## Explicitly excluded

- Token economy / P2E / cashout
- Real payments (Stripe production)
- NFT / marketplace
- Public DAO with treasury / money
- Unbounded AI / Guardian self-patching
- New mechanics during rebaseline window

---

## Latest passed gates (2026-06-25)

| Gate | Result |
|------|--------|
| `python -m compileall aurion_core game studio clients aurion_web tools scripts` | PASS |
| `python -m pytest -q tests/test_forbidden_patterns.py` | PASS |
| `python -m pytest -q tests/test_claim_suggestion_v1.py` | PASS |
| `python -m pytest -q tests/test_player_flow_first_hour_v1.py tests/test_balance_first_hour_v1.py` | PASS |
| `python -m tools.game_selfcheck` | PASS |
| `python tools/game_selfcheck.py` (direct script) | PASS |
| `python -m tools.play_html_golden_loop_gate_v1` | PASS (`PLAY_HTML_GOLDEN_LOOP_PASS`) |
| `python -m tools.play_html_browser_gate_v1` | SKIP (Playwright Chromium not installed locally; golden loop PASS is sufficient for rebaseline) |

**Canonical operator commands:**

```
AURION.cmd verify
AURION.cmd portal
AURION.cmd play
```

Do **not** document ad-hoc `python tools/*.py` as primary entrypoints.

---

## Known limitations

See `reports/KNOWN_LIMITATIONS_ALPHA.md`. Summary:

- PvP basic only
- DAO basic only
- Hero / Mafia / Research shallow unless proven otherwise
- Studio simulated payments only
- Telegram / WebApp basic
- Progress may reset during alpha

---

## Changes in v663 (hygiene only)

1. **`game/mvp/claim_suggestion_v1.py`** — tile-key parsing without `except … continue` (forbidden-pattern invariant in truth/game layer).
2. **`tools/game_selfcheck.py`** — repo-root `sys.path` bootstrap for direct script invocation.
3. **Version metadata** — `VERSION.txt`, `AURION_STATUS.md`, `CHANGELOG.md`, this document aligned.

No golden regen. No tick_runner change. No new gameplay systems.

---

## Verdict

`V663_RELEASE_REBASELINE_PASS`

Browser gate skipped locally (no Chromium); re-run `python -m tools.play_html_browser_gate_v1` after `playwright install` before public alpha.

**Next phase:** B — Human Playtest (5 people × 15 min). Fix P0/P1 only. No new features.
