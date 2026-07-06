# Alpha Regression Ledger (Patch 702)

**Rule:** every P0/P1 bug found during Closed Alpha MUST get a regression test.
No P0/P1 fix may land without a test that would fail before the fix and pass
after it. P2–P4 fixes are encouraged to have tests but are not blocked by this
gate.

Severity scale:

| Level | Meaning |
|-------|---------|
| P0 | crash / can't start / can't finish the demo |
| P1 | a main Game or Studio flow can't be completed |
| P2 | UI confusing, but the flow can still be finished |
| P3 | text / polish / layout |
| P4 | idea / suggestion |

## Regression entries

Add one row per fixed P0/P1 bug. `regression_test` must name a file that exists
under `tests/`. Leave the table empty until the first alpha bug is fixed.

| bug_id | severity | title | regression_test | status |
|--------|----------|-------|-----------------|--------|
| EXAMPLE-000 | P1 | (template row — ignored by the gate) | tests/test_dao_basic_contract_v1.py | open |
