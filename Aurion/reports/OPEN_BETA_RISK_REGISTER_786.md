# Open Beta Risk Register (Patch 786)

| Risk | Impact | Mitigation | Status |
|------|--------|-----------|--------|
| Tester reports shallow systems as bugs | noise, wasted triage | Known Limitations doc + in-app limitations panel + tester guides warn up front | mitigated |
| Parallel-run test contamination | false red builds | guarded ticks, no shared-file mutation in fixtures, deterministic sorts | mitigated |
| Manifest drift on test additions | gate fails | rebuild `TEST_MANIFEST.json` as the last build step; gate verifies frozen state | mitigated |
| Financial-promise wording slips into copy | reputational / legal | `no_financial_promise_gate_v1` (779) scans user-facing surfaces | mitigated |
| Path traversal / unsafe file read | data exposure | `guard_repo_write` + path policy; `security_abuse_audit_v1` (777) | mitigated |
| Dead portal links sent to a human | broken first impression | `portal_no_dead_link_gate_v1` (755) | mitigated |
| Studio FULL delivered without payment | trust break | demo≠full gate + payment_confirmed check | mitigated |
| Server crash leaves a session unrecoverable | tester drop-off | file-based save; `save_load_integrity_contract_v1` (727) | mitigated |
| Evidence contradicts the matrix | dishonest status | Evidence Reconciliation Gate (672) | mitigated |
| No public economy expectations | confusion | Public Copy + Privacy Note state "no real economy/payments" | mitigated |

## Residual risks (accepted for alpha)
- Game depth is shallow in PvP/DAO/Hero/Mafia/Research — accepted, documented.
- No load/scale testing — single-user local only.
- No real security pentest — only a static audit.
