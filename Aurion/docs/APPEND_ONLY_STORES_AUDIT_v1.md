# Append-only store & per-player collection audit (C3)

> **What this is.** BACKLOG C3: reports, wallet ledger, and market offers all grew
> without a bound and only broke on a days-old world — so *what else* grows unbounded?
> This enumerates every append-only store and per-player collection the engine writes,
> and marks which have a cap and which do not. **Report only — no fixes here.** The
> owner decides what gets a cap (some unbounded stores are correct as-is).
>
> Measured against HEAD, 2026-07-22 (v708), read-only. Two axes matter and are easy to
> conflate: **disk growth** (does the file grow forever on disk?) vs **compute per read**
> (does a read fold the whole file, or a bounded tail?). A store can be disk-unbounded
> yet compute-safe if every reader tails it.

## Legend
- **WRITE-CAPPED** — the append path truncates/prunes the file; disk is bounded.
- **READ-BOUNDED** — file grows on disk, but every reader tails it (`_tail_lines` / `[-N:]`), so compute stays O(1)-ish.
- **UNBOUNDED** — append-only, no write cap, and at least one reader folds the whole file (or it is never pruned).

---

## 1. Append-only `.jsonl` stores (workdir)

### WRITE-CAPPED (disk bounded) — safe
| Store | Cap | Where |
|---|---|---|
| `ops/price_discovery.jsonl` | last 1000 lines | tick_runner.py:149, :14520 (tail-rewrite) |
| `reports/production_applied_*.json` | pruned by tick window | reports_retention_v1.prune_production_applied_reports (CONTRACT-19b) |
| `world.json` build/train/upgrade **jobs** | DONE >50 ticks dropped, max 200 | tick_runner.py:2506 |

### READ-BOUNDED (disk grows, compute safe)
| Store | Read bound | Note |
|---|---|---|
| `events.jsonl` | `_tail_lines(100_000)` / last 200 (alliances) | consumed by cursor in the tick loop; disk grows |
| `ops/keys_audit.jsonl` | `_tail_lines(512_000)` (key_economy_v1:95) | disk grows |
| `ops/mint_audit.jsonl` | "bounded tail" read (minting.py) | disk grows |
| `activity_events.jsonl` | `_tail_lines(256_000)` / last 5000 (activity.py) | disk grows |

### UNBOUNDED (append-only, no write cap) — candidates
| Store | Reader behavior | Risk on aged world |
|---|---|---|
| **`ledger.jsonl` + `wallet_ledger.jsonl`** | **`compute_wallet_balances` folds the WHOLE file** (wallet.py:114) | **HIGH** — disk-unbounded AND O(n) full read per hero-BUY / API balance read / season scoring (this is the C2 O(n); NOT per-tick, see C2 note) |
| `commands.jsonl` | cursor-read in tick loop (compute ok) | disk-unbounded (SSOT input; likely must be retained) |
| `region_dominance_ticks.jsonl`, `metrics_tick.jsonl`, `trade_events.jsonl`, `why_feed.jsonl`, `pve_choices.jsonl`, `market_metrics.jsonl`, `market_hoarding_alerts.jsonl`, `stagnation_alerts.jsonl`, `payout_log.jsonl`, `lore.jsonl`, `item_market_journal.jsonl` | mostly write-only telemetry | MEDIUM — disk-unbounded; per-file-op cost hits the D:-disk latency CONTRACT-19c found (~170 ms/op) |
| Error logs: `errors.jsonl`, `market_errors.jsonl`, `pve_errors.jsonl`, `pvp_raid_errors.jsonl`, `guardian_errors.jsonl`, `dao_audit_errors.jsonl`, `game_export_errors.jsonl`, `market_settlement_errors.jsonl`, `keys_guard_alerts.jsonl`, `hero_recovery_audit.jsonl`, `dungeon_key_audit.jsonl`, `season_reset_audit.jsonl`, `epoch_log.jsonl` | append-only | LOW — usually low-volume; unbounded but slow-growing |
| `leaderboard_snapshots.jsonl` | read tails last 100 (season_dominance:302) | LOW — off by default (`stagnation_window_ticks=0`), appended every ~50 ticks when on |

---

## 2. Per-player collections (`players.json` — the HOT file, read+written every tick)

| Collection | Cap | Risk |
|---|---|---|
| `scan_journal` | **CAPPED 200** (`intel.max_scan_journal`, tick_runner:10023) | safe |
| `ux.rewards` buckets, `objectives` | fixed keys | safe |
| **`processed_requests`** | **NO CAP FOUND** — one entry appended per unique `client_request_id` (idempotency dedup), tick_runner:8635 | **HIGH** — grows per command, lives in `players.json` which is loaded+persisted **every tick**, so an active player's dedup list inflates the hot state file over a long beta. Caveat: capping it risks re-accepting an old request id — any cap must keep enough recent ids (e.g. a tick/rolling window), not a bare count. |
| **`seen_tiles`** | **NO CAP** — grows with exploration (deterministic set+sort, tick_runner:1085/2599) | MEDIUM — ultimately bounded by map size, but large on a big map; also in `players.json`. |

---

## 3. Findings (for the owner to triage — no fix applied)

1. **Highest hot-path risk is not a `.jsonl` — it is `processed_requests` inside `players.json`.** Unlike the ledger (folded only on BUY/API/season), `players.json` is read and atomically rewritten **every tick**, so an unbounded per-player dedup list grows the single most write-hot state file. A cap here is the highest-value bound, but it is **idempotency-correctness-sensitive** — it must retain enough recent request ids (window by tick), so it is a real slice, not a one-liner.
2. **`ledger.jsonl` / `wallet_ledger.jsonl`** are both disk-unbounded and O(n)-folded (the C2 finding). A `wallet_balances_snapshot` (fold at append) fixes the O(n); disk still grows unless the raw ledger is also rotated (it likely must be retained for proof).
3. **The many telemetry/error `.jsonl`** are disk-unbounded and, per CONTRACT-19c, the aged-world tick slowdown was the *count of file-ops against the D: disk*, not any single fold. A generic "bounded tail on write" helper (like `price_discovery` already uses) applied to the pure-telemetry logs (`metrics_tick`, `region_dominance_ticks`, `trade_events`, `market_metrics`, `why_feed`, alerts) would cut disk growth without touching truth. `commands.jsonl` and the ledgers are proof/SSOT and should **not** be blindly capped.
4. **Already-capped and correct:** `price_discovery` (1000), `production_applied` reports (prune), `world.json` jobs (200/50-tick), `scan_journal` (200).

**Recommended next slices, in value order (owner decides):** (a) cap `processed_requests` by a tick window + replay test; (b) bounded-tail-on-write the pure telemetry `.jsonl`; (c) the C2 wallet snapshot for the O(n) fold. None applied here — C3 is report-only.
