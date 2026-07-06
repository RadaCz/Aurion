# Client Intake Agent — Setup Guide

## Requirements

- No API key, no network, no LLM required. The deterministic local path is
  the supported production path in this version.
- Aurion Studio order in your customer account (product `client_intake_agent_v1`).

## Steps

1. Open the Studio customer page and select the **Client Intake Agent**.
2. Submit your order (this creates the order record and its audit trail).
3. Fill in the structured intake form — all 11 fields. The agent never guesses:
   missing fields block the run and produce follow-up questions instead.
4. Run the agent. Review the produced drafts (scope, checklist, reply draft).
5. If the run escalated, answer the open questions and run again.
6. Studio operator reviews and records **human approval** (required for this
   MEDIUM-risk product — approval is part of the product, not a delay).
7. After approval (and payment), download the delivery bundle and verify it
   against `manifest.json` (SHA-256 per file).

## Verifying the bundle

Every file in the bundle is listed in `manifest.json` with its SHA-256 hash.
Recompute hashes after download; any mismatch means the bundle is invalid and
must not be used.
