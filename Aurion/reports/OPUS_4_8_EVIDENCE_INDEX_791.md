# Opus 4.8 Closed Alpha — Evidence Index (Patch 791)

One index pointing at every piece of evidence for the closed alpha. Reviewers
start here.

## Phase gates (run these)
| Gate | Command | Verdict |
|------|---------|---------|
| Closed Alpha Candidate | `RUN_CLOSED_ALPHA_GATE.cmd` | CLOSED_ALPHA_CANDIDATE_PASS |
| Game Loop | `RUN_GAME_LOOP_GATE.cmd` | GAME_LOOP_GATE_PASS |
| Game Alpha Depth | `RUN_GAME_ALPHA_DEPTH_GATE.cmd` | GAME_ALPHA_DEPTH_PASS |
| Studio Alpha | `RUN_STUDIO_ALPHA_GATE.cmd` | STUDIO_ALPHA_PASS |
| Unified Product | `RUN_UNIFIED_PRODUCT_ALPHA_GATE.cmd` | UNIFIED_PRODUCT_ALPHA_PASS |
| Telegram Alpha | `RUN_TELEGRAM_ALPHA_GATE.cmd` | TELEGRAM_ALPHA_PASS |
| Open Beta Candidate | `RUN_OPEN_BETA_CANDIDATE_GATE.cmd` | OPEN_BETA_CANDIDATE_PASS |
| Opus 4.8 Complete | `RUN_OPUS_4_8_CLOSED_ALPHA.cmd` | OPUS_4_8_CLOSED_ALPHA_COMPLETE |

## Game evidence
- `reports/game_mvp_matrix_650.json` (9/9 systems)
- `reports/game_loop_gate_720.json`, `reports/game_alpha_depth_730.json`
- `reports/product_demo_632.json/.md`

## Studio evidence
- `reports/studio_saas_matrix_671.json`, `reports/studio_product_matrix_742.json`
- `reports/studio_alpha_gate_745.json`, `reports/STUDIO_ALPHA_EVIDENCE_744.md`

## Portal / Cockpit evidence
- `reports/cockpit_status_681.json`, `reports/proof_registry_683.json`
- `reports/portal_no_dead_link_755.json`, `reports/alpha_build_metadata_752.json`

## Telegram evidence
- `reports/telegram_parity_matrix_769.json`, `reports/telegram_alpha_gate_770.json`

## Tests
- Full suite: `python -m pytest -n auto` (target: 0 failed, 0 skipped)
- Manifest: `tests/TEST_MANIFEST.json` (verified by `test_test_manifest_v1`)

## Limitations & risks
- `reports/KNOWN_LIMITATIONS_ALPHA.md`
- `reports/OPEN_BETA_RISK_REGISTER_786.md`
- `reports/OPEN_BETA_SCOPE_FREEZE_776.md`

## Release notes
- `reports/OPUS_4_8_RELEASE_NOTES_792.md`
