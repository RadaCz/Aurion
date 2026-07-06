# Aurion Operator Runbook — Closed Alpha (Patch 704)

One page for **you** (the operator) to run, test, reset, and package the closed
alpha build. Every command assumes the repo root as working directory.

---

## 1. Install

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Python 3.10+ required. Ports used: Portal 7070, Studio 8080, Game 8098.

## 2. Run

Start the three surfaces (each in its own terminal):

```
python clients/game_api/service.py        # Game API on 8098
python -m studio.http_api_cli             # Studio on 8080
python -m aurion_web.server               # Portal on 7070
```

Open the Portal: http://127.0.0.1:7070/ and click **Play Now**.

## 3. Reset

Wipe only demo/alpha runtime state (never source/tests/docs):

```
RUN_RESET_ALPHA_STATE.cmd --dry-run     # preview
RUN_RESET_ALPHA_STATE.cmd               # delete
```

## 4. Test

```
python -m pytest -n auto                 # full suite (slow, ~6 min)
RUN_CLOSED_ALPHA_GATE.cmd                # 6-step closed alpha gate
RUN_GAME_MVP_MATRIX.cmd                  # 9 game systems
RUN_STUDIO_SAAS_MATRIX.cmd              # Studio SaaS checks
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

Release routine: `python -m tools.scoreboard_verify` before tagging a build.
