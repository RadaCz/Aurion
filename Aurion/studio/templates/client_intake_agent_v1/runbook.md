# Client Intake Agent — Runbook (operator)

## Normal run

1. Customer submits intake → run executes deterministically (no network).
2. Check the run verdict in the run log (`.aurion/logs/agent_runs.jsonl`):
   - `AGENT_RUN_PASS` — drafts ready, proceed to review.
   - `AGENT_RUN_ESCALATED` — drafts ready but flagged (`ambiguous_scope` /
     `policy_blocked`); resolve with the client before approving.
   - `AGENT_RUN_BLOCKED_INPUT` — intake incomplete; send the generated
     follow-up questions to the client. No drafts are produced.
   - `AGENT_RUN_FAILED` — internal failure; the run log contains a stable
     error class code. Investigate server-side; the customer never sees
     exception details.
3. Review `agent/<order_id>/outputs/` drafts.
4. Record human approval (admin action). Approval is server-side truth;
   the bundle cannot be produced without it.
5. Delivery bundle is generated and verified (manifest SHA-256) on download.

## Notes on determinism

- `started_at` / `finished_at` in the run log are logical monotonic sequence
  numbers, not wall-clock time (repo-wide no-timestamp rule).
- The same intake payload always produces the same `run_id`; duplicate run
  requests are idempotent and never produce duplicate log entries or outputs.

## Ambiguity rules (deterministic)

A field is flagged ambiguous when its normalized text is shorter than 12
characters or contains one of: "not sure", "don't know", "no idea",
"anything", "everything", "whatever", "somehow", "maybe", "tbd", "???".
Checked fields: recurring_task, desired_output, success_definition.

## Escalation handling

| Escalation | Operator action |
|---|---|
| missing_input | Forward generated questions to the client. |
| ambiguous_scope | Clarify flagged fields with the client. |
| policy_blocked | Risk policy refused the requested mode; keep human_review_required. |
| low_confidence | Manual review of drafts before sending anything. |
| external_api_failure | Not applicable in deterministic mode; investigate if seen. |
| human_approval_required | Always present for MEDIUM risk; record approval when satisfied. |
