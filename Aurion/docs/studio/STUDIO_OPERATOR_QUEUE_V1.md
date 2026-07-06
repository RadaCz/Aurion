# Studio Operator Approval Queue V1 (A2)

Design note. The queue is a **projection + admin routes + operator UI** on top
of the existing authorities. It creates no new order store and no new approval
path.

## Verified foundations (A2.0 discovery)

1. **User registry**: `studio/auth.py` stores users in
   `<base_workdir>/_auth/users.json` (`{"users": {<user_id>: {...}}}`).
   Auth is enabled iff that file exists (or `AURION_AUTH` override).
2. **Customer workdir enumeration**: NEVER a filesystem scan. Owner ids come
   only from the user registry; each workdir is derived exclusively via the
   existing `resolve_user_workdir(base_workdir, user_id)`
   (`<base>/users/<safe_id>`). With auth OFF there is exactly one tenant:
   the synthetic owner `local` mapped to the base workdir itself.
3. **base vs per-user workdir in http_api**: every authenticated request is
   rewritten to the caller's per-user workdir early in `do_GET`/`do_POST`.
   The operator dispatch therefore hooks in while `base_workdir` is still in
   scope — an admin's OWN per-user workdir is never used to reach customer
   data.
4. **Approving a foreign customer order**: the customer-facing
   `POST /agent/orders/<oid>/approve` operates on the CALLER's workdir, so an
   admin calling it would approve inside their own tenant. The operator route
   `POST /agent/operator/orders/<owner_id>/<order_id>/approve` first verifies
   `owner_id` against the registry, resolves the CUSTOMER workdir via
   `resolve_user_workdir`, and then delegates to the unchanged
   `agent_order_approve()` → `record_human_approval()` → artifact binding.
   No new approval semantics; same audit, same idempotence, same binding.
5. **Projection safety**: only whitelisted scalar fields (see below). No raw
   intake, drafts, tokens, filesystem paths, exception text or unbounded
   logs. Escalations are exposed as counts; blocked reasons as stable codes
   mapped to labels in the UI.

## Queue item projection (whitelist)

owner_id, order_id, agent_id, workflow_phase, order_stage (commercial),
latest verdict, risk_level, ai_mode, approval {required, approved}, paid,
finalized, delivery_blocked_reason (stable code), run_id, attempt,
run_seq (logical finished_at), escalation_count, open_question_count,
next_action (enum: approve / review_escalation / waiting_for_customer /
investigate / awaiting_payment / finalize / delivered / none).

## Determinism

Sort: (0 awaiting approval + ESCALATED, 1 awaiting approval + PASS, 2 rest)
→ owner_id → order_id. No wall-clock anywhere. Pagination: offset/limit,
default 50, max 200; response carries {total, offset, limit}. GET is a pure
read: byte-identical across repeats, workdir fingerprint unchanged. A
malformed customer authority store yields a fail-closed queue item
(`authority_attention_required`, next_action `investigate`) — never an empty
queue and never a falsely approvable row.

## Authorization

Auth ON: admin role required (401 without token — existing global gate;
403 for non-admin). `owner_id` must exist in the registry, else uniform 403
(no existence leak). Auth OFF: local operator, only the synthetic `local`
owner / base workdir; any other owner_id → 403.

## UI

`studio/ui/operator.html` (new, linked from admin.html). The existing
`orders.html` stays a customer page (localStorage-based) and is NOT the
operator queue. Server data rendered via textContent only; single dominant
Approve action; filters Pending / Escalated / Approved / All.
