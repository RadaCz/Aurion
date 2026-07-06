# Open Beta Manual QA Checklist (Patch 787)

Run this by hand before tagging an Open Beta candidate. Tick every box.

## Infra
- [ ] `python -m pytest -n auto` is green (0 failed, 0 skipped).
- [ ] `RUN_UNIFIED_PRODUCT_ALPHA_GATE.cmd` prints UNIFIED_PRODUCT_ALPHA_PASS.
- [ ] Manifest is fresh (`tests/TEST_MANIFEST.json` matches build_manifest).

## Game
- [ ] Beta Start lands in a village on a map.
- [ ] Resources, production/tick, storage caps, suggested action are readable.
- [ ] A build/upgrade queues and shows a finish tick.
- [ ] Last Action Report has a summary + next hint.
- [ ] Map tile shows fog state + travel/claim CTA.
- [ ] Research starts and shows a finish tick.
- [ ] An expedition produces a readable report.
- [ ] Export Proof returns content hashes.
- [ ] Restart the server — the player state is still there.

## Studio
- [ ] Catalog shows products with demo/full pricing.
- [ ] A demo order can be created.
- [ ] Receipt shows order_id, downloads, verify + hash.
- [ ] A nonsense order is rejected with a reason.
- [ ] Admin view lists the order.

## Portal / Telegram
- [ ] Portal links all resolve (no dead links).
- [ ] Evidence dashboard shows gate badges + tester resources.
- [ ] Telegram mini app reaches profile/village/map/report/export.
- [ ] Known Limitations panel is visible and matches the doc.

## Copy / safety
- [ ] No financial promises in any user-facing surface (gate 779).
- [ ] Data Privacy Note is present and accurate.
- [ ] Known limitations warn testers what not to report.

## Reset
- [ ] `RUN_RESET_ALPHA_STATE.cmd` cleans demo state without touching source.
