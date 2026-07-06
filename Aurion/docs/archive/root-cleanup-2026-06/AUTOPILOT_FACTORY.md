# Factory Autopilot

This release contains a deterministic "Factory" bridge and a minimal backlog loop.

## 1) Single work item run

Run one WorkItem JSON and get an Aurion Core verdict:

```powershell
cd Aurion_RELEASE_V98_DEBT_FREE
python -m aurion.tools.factory_autopilot_cli path\to\work_item.json path\to\workdir
```

Outputs:
* prints `FREEZE` or `ROLLBACK`
* writes `workdir\.aurion\contract.generated.json`

### WorkItem schema (minimum)

```json
{
  "goal": "...",
  "scope": ["aurion_core/"],
  "success_criteria": ["file_exists:some.json"],
  "constraints": {"no_nondeterminism": true},
  "max_iterations": 1
}
```

## 2) Backlog loop (Autopilot loop v1)

Directory layout:

```
queue/
  backlog/   # work items to process
  done/      # processed with FREEZE
  failed/    # processed with ROLLBACK or other verdict
```

Run:

```powershell
cd Aurion_RELEASE_V98_DEBT_FREE
python -m aurion.tools.backlog_loop_cli path\to\queue path\to\work_root --max 10
```

Behavior:
* deterministically processes `queue/backlog/*.json` ordered by **priority DESC**, then filename ASC
* creates `work_root/runs/<contract_id>/` per item
* appends audit events (no timestamps) to `work_root/.aurion/backlog_audit.jsonl`
* updates deterministic counter in `work_root/.aurion/backlog_state.json`

Optional WorkItem fields:
* `priority` (int) — higher number runs earlier
* `retries_max` (int >= 0) — when verdict is not FREEZE, the item is retained in backlog until attempts exceed retries_max

Status report:

```powershell
python -m aurion.tools.backlog_loop_cli path\to\queue path\to\work_root --status
```

## Legacy source snapshot

The extracted legacy Factory source is stored as a non-imported snapshot for reference:

```
Aurion_RELEASE_V98_DEBT_FREE/legacy_factory_src/
```

It is not executed or imported by runtime.
