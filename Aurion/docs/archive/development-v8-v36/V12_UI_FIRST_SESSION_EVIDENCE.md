# V12 — UI First Session Evidence

## Purpose

V11 proved the API-level first player session. V12 adds a browserless UI contract and a player-readable evidence surface so the project can prove that the UI has a stable path for a new player before a human is asked to judge fun.

## Added surfaces

- `tools/ui_first_session_contract_v1.py`
- `RUN_UI_FIRST_SESSION_CONTRACT.cmd`
- `reports/ui_first_session_contract/ui_first_session_contract.json`
- `reports/ui_first_session_contract/ui_first_session_contract.md`
- `reports/ui_first_session_contract/ui_first_session_contract.html`
- `reports/first_session_autoplay/first_session_report.html`

## Contract

The UI first-session contract checks that the web client exposes:

1. start / continue surface,
2. map / village / quests / reports / more tabs,
3. next-step and last-action panels,
4. village suggested action binding,
5. map tile action CTA,
6. disabled or rejected action reason text,
7. reports and replay entry points,
8. report next-hint surface,
9. tab routing between map, village and reports.

## Determinism

- No network.
- No wall-clock as truth.
- No random.
- No game state writes.
- Static UI files are read deterministically.

## Operator command

```powershell
RUN_UI_FIRST_SESSION_CONTRACT.cmd
```

or:

```powershell
python -m tools.ui_first_session_contract_v1
```

Expected verdict:

```text
UI_FIRST_SESSION_CONTRACT_PASS
ui_first_session_score: 100/100
```
