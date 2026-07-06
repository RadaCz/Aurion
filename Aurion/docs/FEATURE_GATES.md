# Feature Gates (Vertical Slice)

Aurion contains more systems than the first-session experience should expose.
Feature gates allow the engine to remain complete while the UI reveals systems gradually.

## World config
Vertical Slice is controlled by `world_config.json`:

```json
{
  "vertical_slice": {
    "enabled": true,
    "profile": "vs1",
    "ui_hide": {
      "dao": true,
      "wallet": true,
      "shop": true,
      "research": true,
      "mafia": true
    }
  }
}
```

Notes:
- The default repository configuration keeps `vertical_slice.enabled = false` for backwards compatibility and for existing tests.
- Enabling Vertical Slice should be done in a workdir (runtime data), not by changing core code.

## What the gate means
When Vertical Slice is enabled, the game should behave as follows:

- New players see only the core classic village-strategy loop: village, production, training, PvE, and combat replay.
- Governance, wallet, shop, and other advanced panels are hidden from the first session.
- The engine may still keep these systems implemented, but the UI should not expose them.

## Operational rule
Feature gates are part of the ops/runtime layer.
They must not change deterministic truth rules. They only decide what is visible or allowed at the API layer.


## API behavior
When a surface is hidden by Vertical Slice (`ui_hide`), the corresponding API endpoints return:

- HTTP 403
- body: `{"error": "disabled_by_vertical_slice", "surface": "<name>"}`

This is ops-layer behavior (visibility/abuse control), not truth logic.

## Contract tests and `unhide_vs_surfaces`

`POST /api/game/beta/start` calls `enable_vs1()` which sets `ui_hide` for mafia, dao, research, wallet, and shop. First-session players therefore receive **403** on those APIs — by design.

Depth contract tests and engine e2e tests that must hit those endpoints after bootstrap should call:

```python
from tests._helpers.vs1 import ensure_vs1_contract_surfaces

ensure_vs1_contract_surfaces(str(workdir), "mafia")  # and/or "dao", "research"
```

Implementation: [`tools/enable_vertical_slice_v1.py`](../tools/enable_vertical_slice_v1.py) (`unhide_vs_surfaces`).

**Future option:** split `api_hide` from `ui_hide` so UI stays hidden while API remains testable without unhide. Not required for VS1 ship if contracts use the helper above.

## Repo safety checks
Verification runs include mechanical safety checks:

- Import boundary: truth layers (`aurion_core/`, `game/`) must not import ops layers (`clients/`, `tools/`, `scripts/`, `deploy/`, `aurion_web/`).
- Marker ban: common task markers and standalone ellipsis lines are blocked in code and canonical docs.
