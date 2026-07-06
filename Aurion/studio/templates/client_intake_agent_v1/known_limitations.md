# Client Intake Agent — Known Limitations

1. **Drafts only.** Nothing is sent automatically; every output requires a
   human to review, approve, and send.
2. **No data invention.** Missing intake fields block the run; the agent asks
   follow-up questions instead of guessing.
3. **Structured intake only.** Free-form email parsing is not part of this
   version; the client (or operator) fills the 11 structured fields.
4. **English output.** Drafts are produced in English in this version.
5. **No external integrations.** The agent does not read or write CRM,
   inboxes, calendars, or billing systems.
6. **Deterministic heuristics.** Ambiguity and risk detection are rule-based
   keyword checks — they are auditable and predictable, but they are not
   semantic understanding. Borderline cases escalate to a human by design.
7. **No legal or financial advice.** Intakes that touch finance, health,
   legal, money movement, or irreversible actions raise the risk level and
   force stricter human control; they are never automated.
8. **One intake per run.** Batch processing is out of scope for v1.
