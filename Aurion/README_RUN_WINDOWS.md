# Aurion V48 – Windows quick run (PowerShell)

## HOW TO RUN (V48)

**Aurion V48 is a truly "living" organism:** Set only `OPENAI_API_KEY` and run one command.

### 1) Set OpenAI API Key (PowerShell)
**Important:** In PowerShell, set environment variable using `$env:`.

```powershell
$env:OPENAI_API_KEY="sk-...YOUR_KEY..."
```

Verify:
```powershell
echo $env:OPENAI_API_KEY
```

### 2) Run the Living Organism (One Command)
From repo root (`Aurion_v48`):

```powershell
.\RUN_LIVE_ORGANISM.cmd
```

Or directly:
```powershell
python -m aurion.tools.organism_live_cli queue ..\_aurion_work_root --max 10 --oracle-max 2 --rounds 3
```

### 3) What Happens (V48 Features)

**Automatic Impulse Generation:**
- If backlog is empty, the organism automatically generates safe, deterministic work items
- Impulse types: STUDIO_SELF_CHECK, STUDIO_TEMPLATE_SYNC, GAME_SELF_CHECK, GAME_BALANCE_SANITY, OPS_HYGIENE
- Maximum 3 impulses per run to avoid token burn

**Evidence Reasoner V2 Gate:**
- Oracle proposals are gated with ACCEPT/REJECT/NEED_MORE decisions
- Policy validation (scope/forbidden) before execution
- Automatic context pull for NEED_MORE candidates (max 1 context round per request)
- Rejects out-of-scope, forbidden paths, and repeated patches
- When no candidates are ACCEPT:
  - NEED_MORE → creates context request (`req_*_ctx1.json`) and `resp_*.gated.json` artifact
  - All REJECT → creates `resp_*.gated.json` and marks response as `.rejected_by_gate_src`
  - Response is NOT marked as `.ingested` unless at least one backlog item was created

**Clean Stop:**
- Organism stops when idle: `[AURION] IDLE: no backlog and no impulses generated`
- No infinite loops, no token burn spam
- RunSummary JSON output with stop reason, oracle calls, errors, and statistics

**Oracle Error Handling:**
- Network timeouts and errors are handled gracefully
- Oracle errors are logged to `work_root/.aurion/oracle/audit.jsonl` as `ORACLE_ERROR` events
- Failed requests are marked as `.skipped_error` (not lost, not retried infinitely)
- Truth loop continues even if oracle calls fail

### 4) Offline Mode (No API Key)
If `OPENAI_API_KEY` is not set, organism runs in offline mode:
- Processes existing backlog items
- No oracle requests sent
- No impulse generation (requires API key for full "living" behavior)

### Legacy: Manual Seeding (Optional)
If you want to manually seed work items (not needed in V48):
```powershell
python -m aurion.tools.backlog_loop_cli queue ..\_aurion_work_root --seed-sample 3 --status
```
