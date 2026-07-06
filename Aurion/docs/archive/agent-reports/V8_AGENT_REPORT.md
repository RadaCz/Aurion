# Aurion ZIP v8 — Agent Work Report

Mode: forensic audit + low-risk consolidation patch.

## Goal

Apply as much as possible from the latest verdict without triggering another patch spiral:

- freeze the first product as game-only closed alpha,
- reduce public-facing clone/brand wording,
- harden the fast verification lane against hanging subprocess tests,
- fix the current T0 regression,
- make the first player navigation more focused without breaking legacy UI contracts.

## Contract

### Inputs

- Repository root: this `Aurion/` directory.
- Existing player UI: `clients/game_api/web_ui/` and `clients/telegram_mini_app/static/`.
- Existing verification flow: pytest markers `t0`, `t1`, `slow_io`, `longrun`, `verify.py`, `tools/verify/*`.
- Verdict priorities from the uploaded assessment: product lock, 10-minute loop, public copy cleanup, test timeout hardening, no growth of `service.py` / `tick_runner.py`.

### Outputs

- New product-scope docs:
  - `PRODUCT_LOCK.md`
  - `docs/10_MIN_PLAYTEST.md`
  - `docs/PUBLIC_COPY_LOCK.md`
  - `docs/V8_CONSOLIDATION_SUMMARY.md`
- Test fix:
  - `tests/test_oracle_timeout_param.py`
- Test/verify hardening:
  - `tests/conftest.py`
  - `tools/verify/pytest_shards.py`
  - `tools/verify/test_matrix_runner.py`
- UI/public-copy adjustments:
  - web + Telegram visible title/copy cleanup
  - top player navigation visually reduced to Map / Village / Quests / Reports / More
  - `tab_leaderboard` preserved in DOM but hidden from the default player surface
- Build marker:
  - `AURION_VERSION_V608.txt`

### Invariants

1. After the patch, Core truth-state behavior is unchanged.
2. After the patch, `clients/game_api/service.py` and `game/mvp/tick_runner.py` are not enlarged.
3. After the patch, legacy DOM IDs and `data-travian-tab` attributes remain present so existing UI tests do not break.
4. After the patch, default T0 and T1 verification lanes must not depend on a real OpenAI API key.
5. After the patch, subprocess calls from tests receive a bounded default timeout unless a test supplies its own explicit timeout.
6. After the patch, public HTML titles do not market Aurion as a third-party-brand-like product.
7. After the patch, `verify.py tests --shard-size ... --shard-from ... --shard-to ...` works with the shard runner.

### Postconditions

- `python -m compileall -q clients game tools aurion aurion_core studio scripts tests` passes.
- `python -m pytest -q -m t0` passes.
- `python -m pytest -q -m "t1 and not slow_io and not longrun"` passes.
- Selected UI contract tests pass.
- `python -m tools.verify.play_single_origin_gate --deadline-s 8 --game-port 18098` passes.

### Failure modes

- Missing API key in oracle transport test now fails only if the test forgets to set its fake env key.
- A hanging subprocess in pytest now ends with `subprocess.TimeoutExpired` instead of silently blocking the whole lane.
- Pytest shard collection or shard execution now fails explicitly on timeout.
- UI tab compatibility failure is caught by existing DOM/CSP contract tests.

### Determinism

- Game truth determinism: unchanged.
- Test timeout guard: deterministic under fixed `AURION_TEST_SUBPROCESS_TIMEOUT_SEC`; default is 120 seconds.
- Pytest shard order: still deterministic through sorted collected nodeids.
- UI copy changes: deterministic static file edits.

### Side effects

- File writes listed above.
- No network calls were added.
- No game-state mutation logic was changed.
- No new background daemon was added.
- Verification produced local transient pytest/log artifacts during this agent run; they are excluded from the clean ZIP.

### Thread/process safety

- Runtime/game Core: N/A, not changed.
- Test subprocess guard: pytest-process-local only; safe for test runs, not imported by runtime.
- Verify shard changes: safe under one process per shard runner invocation.

## Verification run in this environment

```text
python -m compileall -q clients game tools aurion aurion_core studio scripts tests
PASS

python -m pytest -q -m t0
76 passed, 1926 deselected, 1 warning

AURION_TEST_SUBPROCESS_TIMEOUT_SEC=20 python -m pytest -q -m "t1 and not slow_io and not longrun"
17 passed, 1985 deselected

AURION_TEST_SUBPROCESS_TIMEOUT_SEC=20 python -m pytest -q \
  tests/test_web_ui_no_inline_travian_tabs_v1.py \
  tests/test_web_ui_dom_contract_v1.py \
  tests/test_ui_default_map_surface.py \
  tests/test_ui_js_node_check_v1.py
6 passed

python verify.py tests --shard-size 2 --shard-from 1 --shard-to 1
Shard 1/1001: OK

python -m tools.verify.play_single_origin_gate --deadline-s 8 --game-port 18098
[AURION][PLAY_SINGLE_ORIGIN][OK]
```

## Not done

- Full `pytest -q` was not run in this environment.
- Browser screenshot flow was not run.
- No large refactor of `service.py` or `tick_runner.py` was attempted.
- No token/DAO/Studio/gameplay mechanics were added.

Runtime důkaz má přednost před plánem.
