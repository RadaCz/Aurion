# Aurion Studio — scope (demo vs production)

> **Canonical path:** `/studio/` on the same origin as Game (`:8080`)  
> **Related:** [CURRENT_SCOPE.md](CURRENT_SCOPE.md) · [ROADMAP.md](ROADMAP.md) Phase 5

Last updated: 2026-06-28

---

## What Studio is today (demo)

| Surface | Status | Notes |
|---------|--------|-------|
| Order form + describe intent | **Live (demo)** | Creates a local demo bundle under Studio workdir |
| Build → verify → deliver ZIP | **Live (demo)** | Receipt + manifest written; no payment |
| Guest continue chip | **Stub** | `localStorage` + `aurion_guest` cookie; not shared OAuth |
| Accounts / billing | **Stub** | UI may reference; Stripe PaymentIntent + webhook when env set |
| Monitoring / SLA dashboards | **Not wired** | Ops tools exist separately; not player-facing |

**Demo rule:** Studio must never regress the Game golden loop. Game API + tick truth are shared infrastructure.

---

## Production target (Phase 5+)

| Capability | Demo today | Production later |
|------------|------------|------------------|
| Authentication | Guest stub, same-origin cookie | Shared session with Portal OAuth |
| Billing | None | Stripe PaymentIntent (`STRIPE_SECRET_KEY`) + webhook (`STRIPE_WEBHOOK_SECRET`) → FULL_READY |
| Delivery | Local ZIP + manifest | Signed artifacts, optional CDN |
| AI mode badge | Deterministic fallback label | Real provider routing with audit trail |
| Multi-tenant orders | Single local workdir | Isolated workdirs per org |

---

## Explicit stubs (do not promise to players)

- **Account registration** on Portal — email saved locally; OAuth deferred
- **Studio billing** — demo free; real Stripe when keys configured (see `studio/payments/adapters.py`)
- **n8n / external orchestration** — integration sketch, not launch path
- **Production monitoring** — gates and reports in repo; no hosted SLA page

---

## Verify

```powershell
python -m tools.run_dev_tests_v1
python -m pytest tests/test_studio*.py -q
```

## Stripe MVP (Starter Pack)

Set env before starting Studio HTTP API:

| Variable | Purpose |
|----------|---------|
| `STRIPE_SECRET_KEY` | Create PaymentIntent on `/pay` with adapter `stripe` |
| `STRIPE_WEBHOOK_SECRET` | Verify `POST /stripe/webhook` → mark order PAID → FULL_READY |

Customer UI: choose **stripe** adapter after demo reaches `PAYMENT_REQUIRED`. Webhook completes delivery without `run_e2e` auto-pay.
