# V17 — Report Journal UI Contract

## Purpose

V17 verifies that the report/replay/proof evidence produced by the automated game loops has a visible player-facing UI home.

Previous versions proved:

- first session through API,
- first-session UI surfaces,
- player-facing copy,
- second loop,
- 30-minute progression proof,
- report/replay/proof filesystem/API discoverability.

V17 adds a browserless UI contract for the route:

```text
Action -> Report Journal -> Replay/Proof -> Outcome Summary -> Next Choice
```

## Added

- `tools/report_journal_ui_contract_v1.py`
- `tests/test_report_journal_ui_contract_v1.py`
- `RUN_REPORT_JOURNAL_UI_CONTRACT.cmd`
- `reports/report_journal_ui_contract/*`

## Also added

- `tools/manual_playtest_packet_v1.py`
- `tests/test_manual_playtest_packet_v1.py`
- `RUN_MANUAL_PLAYTEST_PACKET.cmd`
- `reports/manual_playtest_packet/*`

The manual packet is not a replacement for automated proof. It is the next human-truth capture template for a clean `/game/` pass after the automated proof chain is green.

## Contract

### Inputs

- Static web UI files.
- Static Telegram Mini App files.
- Existing report/replay/proof UI modules.

### Outputs

- `REPORT_JOURNAL_UI_CONTRACT_PASS` or fail.
- JSON, Markdown and HTML evidence report.
- Manual playtest packet artifacts.

### Invariants

- The tool does not start a server.
- The tool does not use network.
- The tool does not mutate game state.
- The tool does not modify Core/truth layers.
- The tool does not require wall-clock time, random, or external services.
- Report/replay/proof must be reachable from player UI surfaces, not only from files.

### Failure modes

- Missing HTML/JS marker produces a failed check with explicit `missing` list.
- Missing report/replay/proof surface produces `REPORT_JOURNAL_UI_CONTRACT_FAIL`.
- CLI exceptions return exit code `2` with an explicit error type.

### Determinism

Purely deterministic static-file audit.

### Side effects

- Writes only `reports/report_journal_ui_contract/*` and `reports/manual_playtest_packet/*` when executed.
- No daemon.
- No Core rewrite.
- No token/NFT/DAO treasury/monetization behavior.
