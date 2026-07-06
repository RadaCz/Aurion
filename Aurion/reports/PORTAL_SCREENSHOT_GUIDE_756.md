# Portal Screenshot Guide (Patch 756)

What to capture when documenting a closed-alpha build for reviewers. Each shot
should show that a human can reach the surface without help.

| # | Screen | URL | Should show |
|---|--------|-----|-------------|
| 1 | Portal landing | http://127.0.0.1:7070/ | Play Now, Open Studio, Quick Start, Known Limitations |
| 2 | Game report | http://127.0.0.1:8098/ → act → report | A Last Action Report with summary + next hint |
| 3 | Studio receipt | http://127.0.0.1:8080/studio/ui/receipt.html | order_id, Download DEMO/FULL, verify + hash |
| 4 | Proof dashboard | http://127.0.0.1:7070/status/alpha_evidence.html | Gate badges + tester resources |
| 5 | Proof Hub | http://127.0.0.1:7070/status/proofs.html | The list of proofs |

## Tips
- Reset demo state first (`RUN_RESET_ALPHA_STATE.cmd`) for a clean shot.
- Capture the **Known Limitations** panel so reviewers don't file expected gaps.
- Keep the browser console open in shot 2 to show no errors.

## Where these surfaces are verified
- Portal links resolve: `tools/portal_no_dead_link_gate_v1.py` (755)
- Evidence dashboard content: `tests/test_alpha_evidence_dashboard_v2_v1.py` (707)
- Build metadata: `tools/alpha_build_metadata_v1.py` (752)
