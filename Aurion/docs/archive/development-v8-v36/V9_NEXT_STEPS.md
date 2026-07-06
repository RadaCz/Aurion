# Aurion v9 — Suggested Next Steps

## Status

v9 reconciles the failing release gates from the user-provided pytest log. The failures were metadata drift, not a broken game loop.

## Next development order

1. Run full default pytest once on Windows and treat that output as the next truth source.
2. If green, do not add mechanics immediately; create a clean Closed Alpha evidence ZIP from this baseline.
3. Next safe feature lane: player-facing clarity only:
   - clearer disabled-button reasons,
   - first-session next-action copy,
   - report/replay discoverability,
   - tester support bundle flow.
4. Next refactor lane: begin strangler extraction around new routes/handlers only. Do not rewrite `service.py` or `tick_runner.py` in bulk.
5. Keep token/NFT/DAO treasury outside the game-only alpha build.

## Gate discipline

After any test-file change:

```powershell
python -m tools.tests_manifest
python -m pytest -q tests/test_test_manifest_v1.py tests/test_aurion_status_is_current_v1.py
```

After any version-marker change:

```powershell
python -m pytest -q tests/test_aurion_status_is_current_v1.py
```

After any service/game surface change:

```powershell
python -m pytest -q tests/test_closed_alpha_gate_v1.py tests/test_opus_4_8_closed_alpha_complete_v1.py
```
