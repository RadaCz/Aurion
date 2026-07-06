# Aurion Runbook (One Page)

This runbook is **operational**, not design. It is the shortest path from zero to:

- Studio order → demo → (payment marker) → full → receipt/manifest bundle
- Game UI → map → action → report/replay surfaces

## 0) Preconditions

- Python is available in PATH.
- You run from repo root.

## 1) Start (Windows)

### Public beta launcher (Game + web launcher)

- Double-click:

```
RUN_BETA.cmd
```

### Studio UI (port 8080)

- Double-click:

```
START_AAA_PORTAL.cmd
```

Or run:

```
AURION_START.cmd
```

## 2) Start (Linux/macOS)

Use the same python entrypoints as in the `.cmd` scripts.

Minimal:

```
python -m clients.game_api.server
```

and (in another shell):

```
python -m studio.http_api
```

## 3) Studio: order → demo → payment → full

1) Open Studio UI:

- http://127.0.0.1:8080/ui/index.html

2) Create an order (choose Template, leave Order ID empty for deterministic id).

3) Download demo from the receipt/one-product screen.

4) Pay (dev): enable **Auto payment** or use the payment endpoint that writes a local marker.

5) Refresh order status; download **Full**.

6) Verify bundle deterministically:

```
python -m studio.bundle_verify_cli --bundle <path_to_zip>
```

## 4) Game: map-first UI

1) Open Game UI:

- http://127.0.0.1:8098/

2) Use map tile panel.

Local play defaults enable UI-only projections (no engine side-effects):

- PvP targets (top-3) from owned village tiles
- World goal hint
- Region id + region owner

These are controlled by env gates (set by `AURION_PLAY.cmd` and `START_AAA_PORTAL.cmd`):

- `AURION_UI_PVP_TARGETS=1`
- `AURION_UI_WORLD_GOAL_TILE=1`
- `AURION_UI_TILE_REGION=1`
- `AURION_UI_TILE_REGION_OWNER=1`

3) Server-side SSOT endpoints:

- GET /api/game/map/tile_explain?...
- GET /api/game/ops/summary

## 5) Proof / release gates

### Canonical tests

Windows shortcut:

```
RUN_TESTS_CANONICAL.cmd
```

CLI:

```
python -m tools.pytest_canonical
```

### Scoreboard verify

Dev evidence:

```
python -m tools.scoreboard_verify --work-root _aurion_work_root --seed 1
```

Ship gate:

```
python -m tools.scoreboard_verify --work-root _aurion_work_root --seed 1 --mode ship
```

## Studio trust proof (receipt)
- UI: http://127.0.0.1:8080/ui/receipt.html?order_id=<ORDER_ID>
- Demo download: /orders/<id>/download?stage=DEMO_READY&latest=1
- Full download: /orders/<id>/download?stage=FULL_READY&latest=1
- Verify: python -m studio.bundle_verify_cli <downloaded_bundle.zip>


## CI (strict)

- Full strict run (requires pytest-xdist; refuses fallback):

  `AURION_CI_FULL_XDIST_STRICT.cmd`

- Install xdist:

  `pip install pytest-xdist`
