# MVP Season Design

## Duration
- Season: 30 days (concept).
- Tick: dev 10s, live 60s.

## Phases
Phases are computed by tick fraction.

### Phase I — EXPANSION (day 1–10)
- Learn loop: build → train → raid
- Loot percent: 0.20
- Morale multiplier: 1.0
- Leaderboard: Power

### Phase II — CONFLICT (day 11–25)
- PvP dominates
- Loot percent: 0.30
- Morale multiplier: 1.0
- Leaderboard: Power

### Phase III — ENDGAME (day 26–30)
- Final drama
- Loot percent: 0.30
- Morale multiplier: 1.5
- Leaderboard: Power

## Season end
At season end the engine freezes the world, writes season_end_<season_id>.json, and attaches proof metadata.
