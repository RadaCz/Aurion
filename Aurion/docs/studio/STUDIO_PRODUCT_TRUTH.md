# STUDIO PRODUCT TRUTH

This document is the single honest statement of what Aurion Studio **is** right now.
If marketing copy, UI text, or a roadmap claim contradicts this file, this file wins.

## Current phase

- `current_phase = AGENT_SERVICE_MVP`
- `current_method = custom agent service` (one operator, narrow scoped agent workflows, built and delivered per client)

## Target customer

- Small business, solo operator, small agency.
- People who have one painful recurring workflow, not enterprises buying a platform.

## What Studio delivers

Studio delivers a **narrow, audited workflow product**:

```
intake → scope → risk → agent contract → validation → human approval → delivery bundle → monitoring proof
```

- Every agent ships with an explicit **agent contract** (what it does, what it must not do, when it escalates).
- **Human approval is part of the product.** MEDIUM and HIGH risk workflows never ship or act without a recorded human approval step. This is a feature, not a limitation.
- **Monitoring is part of the delivery.** Every run writes an auditable run log; the delivery bundle includes run evidence and a monitoring template.
- **AI output is not automatically truth.** Any AI-assisted output is marked with its `ai_mode`, is reviewable, and requires validation and human approval before it is treated as a deliverable. The deterministic local path must work without any AI key, network, or LLM.

## What Studio is NOT (right now)

- NOT a general AI generator ("describe anything, get anything").
- NOT a finished SaaS platform. There is no self-serve multi-tenant production hosting, no SLA product, no billing portal.
- NOT an autonomous agent for everything. The V1 Client Intake Agent never
  accepts a `fully_autonomous` request at ANY risk level — the risk policy
  blocks it (`policy_blocked`) and the run escalates to a human. The enum
  value exists in the contract schema only so the request can be recognised,
  explicitly refused, and revisited in a future version; contract validation
  additionally forbids `fully_autonomous` for HIGH risk workflows.
- NOT an n8n shop. **n8n is a future execution adapter, never the source of truth.** The agent contract, validation, approval, and run log stay in Studio.
- NOT a retainer platform. Retainer/recurring billing is a later phase.
- NOT an AI factory that claims outputs were "approved" unless a human approval record actually exists.

## First product

- `client_intake_agent_v1` — processes a structured client intake, produces a scope draft, missing-information list, project checklist, and a client reply draft. It sends nothing automatically and changes nothing in external systems. Risk: MEDIUM. Mode: `human_review_required`.

## Later phases (explicitly out of scope now)

- Template marketplace / additional agent templates beyond the first proven one.
- Retainer billing, hosting/SLA offerings.
- n8n (or other) execution adapters.
- Live external AI providers as a required dependency.
