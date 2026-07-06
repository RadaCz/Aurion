# Client Intake Agent — Product Scope (template)

## What this agent does

Processes ONE structured client intake at a time and produces drafts for a
human operator:

1. Scope draft (`scope.md`) built only from what the client actually wrote.
2. Missing-information list with concrete follow-up questions.
3. Project checklist for the operator.
4. Client reply draft — for the operator to review and send manually.
5. Escalation decision + human approval state.

## What this agent does NOT do

- It never sends email or messages automatically.
- It never makes legal or financial decisions.
- It never invents missing client data — it asks instead.
- It never writes to external systems (CRM, inbox, billing).
- Its output is a draft until a human approves it.

## Risk and mode

- Risk level: MEDIUM (raised to HIGH automatically when finance / health /
  legal / money movement / irreversible actions are detected in the intake).
- Mode: `human_review_required` — always. Fully autonomous operation is not
  offered for this product.

## Escalation policy

The agent escalates (stops and hands over to a human) on:
`missing_input`, `low_confidence`, `ambiguous_scope`, `policy_blocked`,
`external_api_failure`, `human_approval_required`.

## Delivery

The delivery bundle contains the agent contract, this scope, setup guide,
runbook, known limitations, monitoring template, sample input/output, test
cases, run evidence and a SHA-256 manifest. Delivery requires a recorded
human approval.
