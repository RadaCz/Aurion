# Test lanes (Windows-first)

Aurion has **many tests** and they intentionally cover Core, Studio, and Game.
Local development works best when you run the suite in **lanes**:

## Lanes

### T0 — gate (seconds)
Purpose: invariants/locks/determinism checks that must stay green.

Run:

```bat
RUN_TESTS_T0.cmd
```

### T1 — player & API smoke (1–3 minutes)
Purpose: “human signal” + minimal end‑to‑end flows (register, map, dungeons, DAO, etc.).

Run:

```bat
RUN_TESTS_T1.cmd
```

### FAST — frequent dev loop
Purpose: smoke tests that are safe to run constantly.

Run:

```bat
RUN_TESTS_FAST.cmd
```

### FULL — regression (but skip longrun)
Purpose: most coverage, but **skips soak/longrun** tests.

Run:

```bat
RUN_TESTS_FULL.cmd
```

### FULL_NOIO — regression without slow IO
Purpose: local quick “almost full” without HTTP / heavy file IO tests.

Run:

```bat
RUN_TESTS_FULL_NOIO.cmd
```

### SOAK — longrun (nightly)
Purpose: long simulations and strict invariant guards.

Run:

```bat
RUN_TESTS_SOAK.cmd
```

## Rules

1. `pytest` runs the default lane (skips `longrun`). Use lanes for explicit coverage and repeatability.
2. If you touch Core truth logic: run **T0 + FULL**.
3. If you touch API/UI: run **T1 + FULL_NOIO**.
4. If you touch economy/balancing: run **SOAK** at least once before release.
