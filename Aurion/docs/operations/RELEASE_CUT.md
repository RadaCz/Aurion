# Release cut checklist (v706+)

Run this sequence for every version cut. Keeps gates, manifest, and chronology aligned.

## Steps

1. Bump `VERSION.txt` to match the cut (e.g. `706`).
2. Add `AURION_VERSION_V<NNN>.txt` at repo root; move the previous marker to `versions/archive/`.
3. Update `AURION_STATUS.md`:
   - `Last update: v<NNN>` near the top
   - One bullet summarizing the cut (gates, scope, NEXT)
4. Regenerate test manifest:
   ```powershell
   python -m tools.tests_manifest
   ```
5. Dev lane (daily):
   ```powershell
   python -m tools.run_dev_tests_v1
   ```
6. Pre-release full suite:
   ```powershell
   pytest -n auto -q
   ```
7. Release candidate gate:
   ```powershell
   AURION.cmd verify rc
   ```
8. Human playtest note in `reports/playtests/` (even solo self-play).

## Do not

- Ship with stale `TEST_MANIFEST.json` (closed alpha gate fails on `manifest_up_to_date`).
- Promise DAO/P2E/wallet in release notes unless explicitly unhidden in VS1.
- Skip `AURION_STATUS.md` version line — `test_aurion_status_is_current_v1` enforces it.
