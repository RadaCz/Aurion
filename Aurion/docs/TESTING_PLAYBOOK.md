# Testing Playbook (fast dev vs soak)

This project intentionally contains **tick-heavy** and **IO-heavy** tests.

Default lane:
- plain `pytest` skips tests marked `longrun` (to keep day-to-day runs fast)
- pass `--run-longrun` to include the long simulations

For Windows convenience, use the provided `.cmd` runners.

## Runners (Windows)

### 1) T0 gate (core axioms)
Runs only the fastest non-negotiable contracts:

```cmd
RUN_TESTS_T0.cmd
```

Typical coverage:
- canonical JSON bytes / sorting
- proof-hash determinism
- forbidden patterns / locks

### 2) Fast dev full (no longrun, no slow_io)
Use while iterating on logic/core/game rules:

```cmd
RUN_TESTS_FULL_NOIO.cmd
```

### 3) Full (no longrun)
This is the default "real" suite for normal work. It includes HTTP tests.

```cmd
RUN_TESTS_FULL.cmd
```

### 4) Smoke
Minimal set intended to finish quickly.

```cmd
RUN_TESTS_SMOKE.cmd
```

### 5) T1 (player-belief slice)
End-to-end tests that validate what a human player would believe.

```cmd
RUN_TESTS_T1.cmd
```

### 6) Soak / Longrun
Tick-heavy proofs and long simulations.

```cmd
RUN_TESTS_SOAK.cmd
```

Or run everything explicitly:

```cmd
RUN_TESTS_ALL.cmd
```


## Markers

- `longrun`: tick-heavy tests (hundreds/thousands of ticks). Skipped by default unless `--run-longrun` is passed.
- `slow_io`: server boot / subprocess / filesystem heavy tests.
- `t0`: fast contract gate.
- `t1`: player-belief gate.

## Profiling

To find time sinks:

```cmd
python -m pytest -q --durations=30
```

The goal is: **time sinks must be clearly marked** (`longrun` or `slow_io`) so normal development stays fast.
