# CORE TRUTH CONTRACT (v1)

This document formalizes **CORE PRAVDA** for Aurion.

## What is Truth?

Truth is the minimal set of files that define the authoritative state of the organism.
Truth must be:
- deterministic
- replayable
- hashable (single `truth_hash`)

Truth lives in the **workdir** (`AURION_DATA_DIR`).

## Truth State Files (v1)

The contract enumerates truth files in a fixed order (no filesystem enumeration).
Default list (see `aurion_core/truth.py`):

- `world.json`
- `players.json`
- `villages.json`
- `heroes.json`
- `expeditions.json`
- `alliances.json`
- `market.json`
- `dungeons.json`
- `poi_state.json`
- `research.json`
- `occupied_tiles.json`
- `tiles.json`
- `audit.json`
- `ruleset.json`
- `world_meta.json`
- `commands.jsonl` (append-only)
- `events.jsonl` (append-only)
- `epoch_log.jsonl` (append-only)
- `activity_events.jsonl` (append-only)

Missing files are ignored (they are simply not part of the bundle until they exist).

## NOT Truth (excluded)

Anything ops/debug/cache:
- `ticker_status.json`, `leaderboard.json`, `latest_tick_summary.json`, `player_stats.json`
- metrics dumps, debug dumps
- UI caches and session caches

## Truth Hash

`truth_hash = sha256(truth_bundle_bytes)` where the bundle is:
- ordered by contract list
- each file contributes both its relative name and bytes

All proofs / decisions must reference `truth_hash`.

## Truth Epoch

Any verified step can append to `epoch_log.jsonl`:
- kind: `tick | patch | rollback | verify | freeze | recover`
- truth_hash_before / truth_hash_after
- deterministic meta (avoid wall-clock time)
