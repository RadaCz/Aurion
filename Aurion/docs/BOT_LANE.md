# BOT_LANE (baseline + drift)

BOT_LANE je deterministická "stabilizační" lane pro rychlé odhalení driftu (pacing/volume/error spam), i když je pytest zelený.

## Co to dělá

1) Spustí pevně daný smoke/flow pytest suite (UI+onboarding+sim) – volitelné.

2) Spustí deterministickou tick sim (`tools.long_run_sim`) do workrootu mimo repo.

3) Sběr metrik: počty řádků v SSOT JSONL (events/ledger/commands/epoch/activity), počet reportů, počet guardian error řádků.

4) Baseline: uloží metriky jako kanonický JSON.

5) Drift check: porovná metriky proti baseline a vyrobí drift report.

## Použití (Windows)

### 1) Zapiš baseline (1×)

`AURION_BOT_LANE_BASELINE_WRITE.cmd`

### 2) Kontrola driftu (opakovaně)

`AURION_BOT_LANE_CHECK.cmd`

Výstupy:

`../_bot_lane_wr/out/bot_lane/`

- `bot_lane_metrics.json`
- `bot_lane_drift.json`
- `bot_lane_summary.json`

## Poznámky

- Metriky jsou schválně nízko-entropické (počty, SSOT fields) – aby drift byl signál, ne šum.
- Workroot se při běhu čistí (sim workdir se vždy smaže).
