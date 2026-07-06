# LOCKS (Release Gates)

This repo treats **game baseline determinism** as a hard release gate.

- `game/golden/baseline_v1.json` is part of the **VERIFY_GAME** release gate.
- Any gameplay semantics change must introduce **baseline_v2** (new golden hash) and update the gate accordingly.
