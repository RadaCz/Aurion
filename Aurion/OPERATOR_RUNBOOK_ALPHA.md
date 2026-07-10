# Aurion Operator Runbook — Closed Alpha

_Last updated: 2026-07-10 (v708)._ One page for **you** (the operator) to run, test, reset, and package the closed alpha build. Every command assumes the `Aurion\` folder as working directory.

---

## 1. Install

```
SETUP_FIRST_TIME.cmd
```

(Python 3.10+ required; the script handles venv + requirements.)

## 2. Run

The canonical player stack is **single-origin** — one command:

```
AURION.cmd play          # game + web on http://127.0.0.1:8080/play.html
AURION.cmd stop          # free stuck ports (502)
```

Studio UI is served under `/studio/` on the same origin. The old three-terminal setup (Portal 7070 / Studio 8080 / Game 8098) is legacy — do not hand testers the portal.

## 3. Reset

Wipe only demo/alpha runtime state (never source/tests/docs):

```
RUN_RESET_ALPHA_STATE.cmd --dry-run     # preview
RUN_RESET_ALPHA_STATE.cmd               # delete
```

## 4. Test

```
AURION.cmd verify                        # dev lane (~4 min) — daily default
AURION.cmd rc                            # release candidate gate (~5 min)
AURION.cmd verify full                   # full suite (batched)
RUN_CLOSED_ALPHA_GATE.cmd                # legacy 6-step closed alpha gate
```

Never run the full suite when iterating — run targeted files instead.

## 5. Collect evidence

```
RUN_AURION_PRODUCT_DEMO.cmd             # writes reports/product_demo_632.*
python tools/closed_alpha_evidence_pack_v1.py
python tools/proof_registry_v1.py
```

Evidence lands in `reports/`. The visual dashboard is
`aurion_web/status/alpha_evidence.html`.

## 6. Package

```
RUN_CLOSED_ALPHA_1.cmd                  # integration gate -> CLOSED_ALPHA_1_PASS
```

The release pack excludes `__pycache__`, `.venv`, `.pytest_cache`, `tmp/`.

## 7. Known failures

- Opt-in Playwright UI lane is not wired (static click-path contracts cover it).
- Studio payments are stubbed (`local_marker` adapter only).
- See `reports/KNOWN_LIMITATIONS_ALPHA.md` for the full list.

## 8. Where logs are

- Game/Studio servers log to stdout/stderr in their terminals.
- Per-action reports: `<workdir>/reports/last_action_<player_id>.json`.
- Gate/demo reports: `reports/*.json` and `reports/*.md`.

## 9. How to report a bug

Drop a JSON file into `reports/alpha_feedback/` following the
`alpha_feedback_v1` schema (see `reports/alpha_feedback/README.md`), then:

```
python tools/alpha_feedback_validate_v1.py
```

Every P0/P1 fix must be logged in `reports/ALPHA_REGRESSION_LEDGER.md` with a
regression test.

---

Release routine: `AURION.cmd rc` before tagging a build.
