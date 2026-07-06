# Studio Manual Tester Scenario (Patch 743)

For a human tester. Create one order without our help and tell us if it felt
like a service.

## Before you start
- Studio server running on port 8080 (see OPERATOR_RUNBOOK_ALPHA.md).
- Open: http://127.0.0.1:8080/studio/ui/products.html (or Portal → Open Studio).

## Do this, in order
1. Look at the **product catalog**. Is it clear what Studio offers and what each
   product costs (demo vs full)?
2. **Create a demo order** for any product.
3. Open the **order status / receipt**. Can you tell:
   - what you ordered?
   - what you received?
   - that there is a verifiable proof / hash?
4. Find the **download** button or placeholder. Is the state clear (ready /
   pending / requires payment)?
5. Open the **admin view** (`admin.html`). Does the order appear in a queue?

## Tell us
- Did it feel like a service or like an internal debug tool?
- Where did the wording confuse you?
- Was anything missing that a real customer would expect?

## Do NOT report these (intentionally not finished)
- Payments are **stubbed** — no real money, no real delivery.
- FULL delivery is demo-mode only.
Full list: `reports/KNOWN_LIMITATIONS_ALPHA.md`.

## How to file it
Drop a JSON file into `reports/alpha_feedback/` with `area: "studio"`.
