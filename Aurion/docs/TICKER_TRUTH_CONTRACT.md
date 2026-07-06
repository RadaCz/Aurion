# Ticker Truth Contract

## Status: Realtime Non-Truth Scope

The Game ticker (`clients/ticker/ticker_service.py`) operates in **realtime mode** and is **explicitly excluded from the truth-hash scope**.

### Contract

1. **Wallclock Usage**: The ticker uses `time.sleep()` and wallclock time to maintain realtime tick intervals.

2. **Non-Truth Scope**: The ticker is **not part of the deterministic truth-hash scope**. This means:
   - Ticker state changes do not affect deterministic hashing
   - Ticker timing is not part of proof/verification
   - Ticker can use nondeterministic primitives (time, sleep)

3. **Supervisor Integration**: The supervisor marks ticker processes with `truth_scope: false` in `stack_status.json`.

4. **Deterministic Alternative**: For deterministic game state evolution, use `game.mvp.tick_runner.run_tick()` directly (no time.sleep).

### Rationale

- Game ticker needs realtime behavior for live gameplay
- Truth scope is reserved for deterministic, verifiable operations
- Separation allows both realtime and deterministic game modes

### Implementation

- `stack_status.json` includes `processes.game.truth_scope: false`
- Ticker uses `time.sleep()` for interval management
- Supervisor does not require ticker to be deterministic
