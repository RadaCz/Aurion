# V21 — One More Click Bot

## Purpose

V21 adds a deterministic player-proxy gate that asks whether the player has a visible reason to click again after each meaningful early action.

It checks the chain:

```text
first build -> readable result -> next click
travel/explore -> readable result -> next click
second build -> readable result -> next click
UI reward/next-step/report/proof surfaces remain present
```

## Contract

### Inputs

- repository files under `clients/game_api/web_ui/`
- deterministic `tools.progression_30min_autoplayer_v1`
- local workdir and report directory

### Outputs

- `reports/one_more_click_bot/one_more_click_report.json`
- `reports/one_more_click_bot/one_more_click_report.md`
- `reports/one_more_click_bot/one_more_click_report.html`
- verdict: `ONE_MORE_CLICK_READY`, `ONE_MORE_CLICK_WEAK`, or `ONE_MORE_CLICK_BLOCKED`

### Invariants

1. The bot never mutates Core truth state directly.
2. The bot does not add daemons or background services.
3. The bot must not claim the game is fun.
4. Every failed step must produce a suggested fix.
5. `ONE_MORE_CLICK_READY` requires score >= 90 and zero failed steps.
6. A missing first-build result or next click is P0/blocking.
7. Report artifacts are canonical JSON/MD/HTML evidence, not runtime truth.

### Failure modes

- Missing UI source file -> `FileNotFoundError`.
- Broken progression source -> `ONE_MORE_CLICK_BLOCKED`.
- Missing first-build feedback -> P0.
- Missing later next-click guidance -> P1.

### Determinism

Deterministic for fixed repository input and fixed progression autoplayer output. No random, no external network, no wall-clock truth.

### Side effects

Writes only workdir and `reports/one_more_click_bot/*`.
