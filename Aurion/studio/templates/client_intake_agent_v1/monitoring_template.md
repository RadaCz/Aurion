# Client Intake Agent — Monitoring Template

Monitoring is part of the delivery. Every run appends one auditable record to
`.aurion/logs/agent_runs.jsonl` (append-only; idempotent per `run_id`).

## Run record fields

| Field | Meaning |
|---|---|
| run_id | Deterministic id (hash of order + intake payload). |
| order_id / agent_id | Which order and agent produced the run. |
| started_at / finished_at | Logical monotonic sequence numbers (not wall-clock). |
| inputs_present | Which intake fields were provided. |
| steps_completed | Executed workflow steps, in order. |
| outputs_created | Relative paths of produced drafts. |
| escalations | Stable escalation codes. |
| errors | Stable internal error class codes (empty on healthy runs). |
| approval_state | `human_approval_required` or `approved`. |
| verdict | `AGENT_RUN_PASS` / `AGENT_RUN_ESCALATED` / `AGENT_RUN_FAILED` / `AGENT_RUN_BLOCKED_INPUT`. |

## Weekly monitoring checklist

- [ ] Count runs per verdict; investigate any `AGENT_RUN_FAILED`.
- [ ] Review `AGENT_RUN_ESCALATED` runs — are the same fields ambiguous
      repeatedly? Improve the intake form wording.
- [ ] Review `AGENT_RUN_BLOCKED_INPUT` — which fields do clients skip most?
- [ ] Confirm every delivered bundle has a matching human approval record.
- [ ] Verify the run log is append-only (no gaps in logical sequence).

## Customer-facing summary

Customers see only the whitelisted projection (verdict, approval state,
escalation labels, step/output names). Internal error text is never exposed.
