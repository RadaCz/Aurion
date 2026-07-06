# One-button boot (Windows)

Goal: **one command for humans**.

## Canonical entrypoint

- Double-click: `AURION.cmd`
- CLI usage: `AURION.cmd <action> [args...]`

`AURION.cmd` is a short alias that forwards to `AURION_START.cmd`.

## Supported actions

- `portal` / `start` — starts the Portal (web + studio + game)
- `organism clean|noclean` — starts Supervisor runtime
- `verify` — fast release gate (T0 + T1)
- `tests t0|t1|full|soak|all` — test lanes
- `status` — prints status + last report (if available)
- `stop` — stop portal
- `logs` — open logs folder

## Legacy scripts

Some older `.cmd` files are kept as compatibility wrappers.
New documentation and troubleshooting should reference **only** `AURION.cmd`.
