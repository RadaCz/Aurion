# Live Organism (Oracle + Truth Loop)

Goal: with only `OPENAI_API_KEY` set, run a single command that:
1) sends pending oracle requests (outbox -> OpenAI -> inbox)
2) ingests oracle responses (inbox -> queue/backlog)
3) executes backlog loop (apply patch_bundle -> tests -> verdict -> rollback/freeze -> gold)

## Setup (PowerShell)

```powershell
$env:OPENAI_API_KEY="YOUR_KEY"
```

## Run

From `Aurion_RELEASE_V98_DEBT_FREE`:

```powershell
.\RUN_LIVE_ORGANISM.cmd
```

Or directly:

```powershell
python -m aurion.tools.organism_live_cli .\queue .\work_root --max 10 --oracle-max 2
```

## Safety invariants
- OpenAI is an **oracle** only (nondeterministic suggestion).
- Aurion truth pipeline is the **authority** (deterministic): apply -> tests -> verdict -> rollback/freeze.
- Oracle patches are validated against request `contract_scope`/`contract_forbidden` before being accepted.
- Anti-loop guards prevent infinite oracle cycles.
