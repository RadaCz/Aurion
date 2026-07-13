# Studio LIVE in 10 minutes

> **Covers:** shortest possible path from a working local Studio to accepting
> real orders and real payments. Every step below is either already automated
> or a one-line command. The only step Claude physically cannot do for you is
> pasting your live Stripe keys and pointing DNS at your server — everything
> else is either code that already runs or a well-defined script.

**Prerequisites (already true in this repo — verify only):**

- Local E2E is green: `python -m pytest tests -q -k "studio and not n8n"` → 406/0.
- Bundle verification passes: `python -m studio.bundle_verify_cli --self-check`.
- `docs/studio/STUDIO_PRODUCT_TRUTH.md` matches the flow you want to charge for.

Time budget: **10 minutes**, ~7 of which are copy-paste. Skip the "why" boxes
if you know why; they exist so a future you or a partner can follow the same
steps without re-reading the whole codebase.

---

## 0. What's already done (so you don't over-check)

- Catalog → order → payment → generate → deliver → confirm is a single call
  in `studio.e2e.run_e2e(workdir, order_id, auto_payment=True)`; it is
  deterministic (no timestamps, no randomness) and idempotent (re-running
  writes byte-identical bundles).
- Four payment adapters ship in `studio/payments/adapters.py`:
  - `LocalMarkerAdapter` — plain PAID file.
  - `StubPaymentAdapter` — schema-versioned PAID file (default for `auto_payment=True`).
  - `StripeLikeAdapter` — full deterministic PaymentIntent lifecycle
    (`REQUIRES_CONFIRMATION` → `SUCCEEDED`) with intent ids derived from a
    SHA-256 of the order id. No external network.
  - Real Stripe wrappers (`_stripe_api_post`, `_stripe_verify_webhook`) — stdlib
    only, no `stripe` pip package needed.
- Deliverable bundle export writes a `sha256`-manifest ZIP with contract +
  proof at the root; a receiver can re-verify with
  `python -m studio.bundle_verify_cli path/to/bundle.zip`.

**If any of the above fails,** stop and fix the local suite before continuing.
Do not put Stripe live keys anywhere near a broken tree.

---

## 1. Get your Stripe LIVE keys (3 min)

1. https://dashboard.stripe.com → **Developers → API keys**.
2. Reveal **Live** secret key (`sk_live_...`).
3. https://dashboard.stripe.com/webhooks → **Add endpoint**.
4. Endpoint URL: `https://<your-domain>/studio/webhook/stripe` (pick your host now).
5. Events to send: `payment_intent.succeeded`, `payment_intent.payment_failed`,
   `checkout.session.completed` (add others only if you'll actually route them).
6. After creating: click the endpoint → **Signing secret** → reveal (`whsec_...`).

Keep both keys open in a text buffer — you'll paste them in step 3.

---

## 2. Server env for live payments (30 sec)

Set the following environment variables in the shell that will run the Studio
HTTP API (Windows: `setx` persists; Linux/Mac: export in your systemd unit or
`.env` loader):

```
AURION_STRIPE_SECRET_KEY=sk_live_...
AURION_STRIPE_WEBHOOK_SECRET=whsec_...
AURION_STUDIO_PAYMENT_ADAPTER=stripe
AURION_STUDIO_WORKDIR=/aurion/studio_work
```

- `AURION_STRIPE_SECRET_KEY` — used by `_stripe_api_post`.
- `AURION_STRIPE_WEBHOOK_SECRET` — used by `_stripe_verify_webhook`.
- `AURION_STUDIO_PAYMENT_ADAPTER` — switches the default adapter used by
  `advance_to_full` from `stub` to real Stripe.
- `AURION_STUDIO_WORKDIR` — the persistent Studio worktree (payments, runs,
  exports live here); back it up.

**Never commit these values.** `.env.example` in the repo lists the names, not
the values. `git status` should show no changes.

---

## 3. Smoke against Stripe TEST (3 min)

Before flipping the switch, verify the wiring against Stripe TEST keys so a
real charge doesn't discover a bug.

Repeat step 1 with your `sk_test_...` and matching `whsec_...` (test).
Point the same env vars at those.

Then, in the Studio workdir:

```
python -m studio.e2e_cli --order-id smoke_test_001 --auto-payment
```

Expected result: `bundle_verify: ok`, PAID marker exists at
`payments/smoke_test_001.json`, `runs/orders/smoke_test_001/FULL/.../proof.json`
matches contract, `exports/smoke_test_001_*.zip` verifies self-consistently.

Cross-check in the Stripe Test dashboard: one succeeded PaymentIntent with the
matching order id in `metadata`.

**If any of those five checks fails, stop.** Don't paste live keys until the
test flow is byte-clean.

---

## 4. Flip to LIVE (30 sec)

Replace `sk_test_...` with `sk_live_...` and `whsec_test_...` with
`whsec_live_...` in the env vars from step 2. Restart the Studio HTTP API
process:

```
python -m studio.http_api_cli --port 8443 --workdir /aurion/studio_work
```

You can put nginx/Caddy in front for TLS termination — nothing about the
Studio API assumes a particular reverse proxy. `LIVE_BETA_OPS.md` covers TLS
+ host binding for the game side; the same pattern works for Studio.

---

## 5. First real order (30 sec)

Post an intake to `/studio/order` with a real customer email + description +
featured product id. The API creates the order, `advance_to_full` runs
demo → `PAYMENT_REQUIRED`, hosted Stripe checkout returns the intent id, a
webhook lands `payment_intent.succeeded`, and the second `run_e2e` call
produces the FULL bundle and delivery URL.

Delivery URL points at `exports/<order_id>_<run_id>.zip`; the bundle carries
its own SHA-256 manifest so the customer can verify what they got.

---

## 6. Rollback (any time)

- Immediate: set `AURION_STUDIO_PAYMENT_ADAPTER=stub` and restart. New orders
  go back to the deterministic stub; existing paid orders keep their PAID
  markers. Stripe stops seeing new PaymentIntents.
- Refund: refund from the Stripe dashboard; the local PAID marker stays (so
  the delivered bundle URL stays valid) — refund status lives in Stripe.
- Full stop: revoke the LIVE secret key in the Stripe dashboard. Restart the
  process to force a token error on the next call.

---

## What Claude cannot do for you

1. Reveal or paste your Stripe LIVE keys (you do this in the dashboard).
2. Create the webhook endpoint on your Stripe account.
3. Point DNS at your server / configure TLS certificates.
4. Answer support email for real customers.

Everything else is either already in the repo or a scripted step above.

---

## What to watch after LIVE

- `payments/` grows one PAID file per order — good.
- `exports/` grows one ZIP per FULL — good.
- Stripe dashboard `Failed` count > 0 — investigate; usually a client card issue.
- `runs/orders/<id>/FULL/.../proof.json` missing after a webhook — check
  `_stripe_verify_webhook` logs (bad signature → wrong `whsec_...`).

---

## References

- `studio/e2e.py` — end-to-end runner.
- `studio/payments/adapters.py` — payment adapters.
- `studio/http_api.py` — HTTP API + Stripe webhook handler.
- `studio/bundle_verify.py` — bundle self-verification.
- `docs/studio/STUDIO_PRODUCT_TRUTH.md` — what Studio actually sells.
- `docs/ops/LIVE_BETA_OPS.md` — the sibling doc for the game side (host, LAN, ops).
