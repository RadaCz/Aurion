# AURION 604 — Unified Product Journey Plan

**Date:** 2026-06-10
**Status:** DELIVERED

---

## Strategic Context

Aurion follows a single vertical path from Portal through Game through Studio to Export and Evidence.
No random feature development. Every patch closes one gap in that path and proves it with a contract test.

```
Portal → Game API → Studio → Export → Evidence (proof report)
```

Patch 604 introduces the first cross-system contract: a single script that boots both servers,
walks the full journey, and writes a JSON proof document.

---

## Deliverables

| File | Purpose |
|------|---------|
| `tools/unified_product_journey_contract_v1.py` | Journey orchestrator — 2 servers, 12 steps, proof report |
| `tests/test_unified_product_journey_contract_v1.py` | 3 contract tests: steps, schema, cross-system evidence |
| `RUN_PRODUCT_JOURNEY_CONTRACT.cmd` | Windows runner |
| `RUN_PRODUCT_JOURNEY_CONTRACT.sh` | POSIX runner |
| `reports/AURION_604_PRODUCT_JOURNEY_PLAN.md` | This file |

---

## Journey Sequence (12 Steps)

```
01  game_health           GET  /api/health               (Game API)
02  studio_health         GET  /health                   (Studio)
03  game_new_player       POST /api/game/beta/start      (Game API)
04  game_tick_register    TICK in-process (n=1)
05  game_profile          GET  /api/game/profile         (Game API)
06  game_map_scan         GET  /api/game/map             (Game API)
07  game_export           GET  /api/game/export          (Game API)
08  studio_catalog        GET  /catalog                  (Studio)
09  studio_order_create   POST /studio/order/create      (Studio)
10  studio_orders_status  GET  /studio/orders/status     (Studio)
11  studio_order_verify   SYNTHETIC — order_id in orders_status
12  journey_proof         SYNTHETIC — cross-system evidence gate
```

### Step Status Vocabulary

| Status | Meaning |
|--------|---------|
| `ok` | Step ran and succeeded |
| `blocked_missing_public_contract` | Step requires capability not yet in public API |
| `skipped_dependency_blocked` | Prior required step was blocked or failed |
| `fail` | Step ran and produced an unexpected result |

---

## Contract Invariants

- `game_health` and `studio_health` must be `ok`. Any failure aborts the sequence with exit 2.
- `game_tick_register` is `blocked_missing_public_contract` in `--game-url` external mode.
- `studio_order_verify` is `skipped_dependency_blocked` if `studio_orders_status` failed.
- `journey_proof` is `ok` iff both `game_export_ok` and `studio_order_created` are True.
- `failed_steps` list in the report is empty when `ok: true`.

---

## Cross-System Evidence Fields

```json
{
  "cross_system_evidence": {
    "game_export_ok": true,
    "studio_order_created": true,
    "player_id": "<uuid>",
    "order_id": "<deterministic-id>"
  }
}
```

Both `player_id` and `order_id` must be non-empty for the journey to be considered complete.

---

## Test Gate

```
pytest -n auto → 0 failed, 1 skipped
```

Three test functions in `tests/test_unified_product_journey_contract_v1.py`:

1. `test_journey_steps_no_fail_v1` — All 12 steps present, none with `step_status=fail`
2. `test_journey_report_schema_v1` — Report file exists, schema correct, all top-level fields present
3. `test_journey_cross_system_evidence_v1` — `game_export_ok=True`, `studio_order_created=True`, `player_id` and `order_id` non-empty

---

## Exit Codes

| Code | Meaning |
|------|---------|
| 0 | All steps ok or blocked/skipped (no failures) |
| 1 | Some steps failed |
| 2 | Exception — server startup or probe timeout |

---

## Roadmap

| Patch | Title |
|-------|-------|
| 605 | Player Journey UI Proof |
| 606 | Studio UX Proof |
| 607 | Portal Integration Proof |
| 608 | Test Quality Matrix |
| 609 | Endpoint Inventory Contract |
| 610 | Command Inventory Contract |
