# Studio lock (product gate)

Studio is considered **LOCKED** when these statements remain true.

## Canonical production entrypoint

There is exactly one “production truth” CLI:

- `python -m studio.production_cli WORKDIR --once`
  - processes backlog once and exits
- `python -m studio.production_cli WORKDIR --watch`
  - polls and processes backlog repeatedly

It must not depend on wall-clock timestamps for decisions.

## Order contract and option schema

- A template catalog exists (`studio.catalog`).
- Options are validated against the catalog.
- Unknown keys and missing required keys are **errors**.
- Errors are explicit: `invalid_options: ...` (no silent fallbacks).

## Payment gate

- After demo generation, order status becomes `PAYMENT_REQUIRED`.
- Full generation only happens after a paid marker exists:
  - `WORKDIR/payments/<order_id>.json`
- A Stripe integration later should only write this marker (no changes to core logic).
- `--auto-payment` exists for internal tests and demos.

## Deterministic delivery

- Exported ZIPs are deterministic for the same inputs.
- Manifest append-only; items are deduped by `sha256`.

## Verify is authority

- `python -m studio.bundle_verify_cli <zip>` is the single authority for whether a bundle is valid.

## Minimal UI

Studio serves a thin UI:

- `Form → Submit → Status → (Pay) → Download`
- It uses `/catalog`, `/intake`, `/pay`, `/orders/<id>/download?latest=1`.
