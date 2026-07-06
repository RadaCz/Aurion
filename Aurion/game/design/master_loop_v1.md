# Master Game Loop v1 - Aurion Game 1.0 → 1.1

## Overview

This document describes the explicit master game loop that connects all game systems into a coherent player journey.

## ASCII Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│                    AURION MASTER GAME LOOP                       │
└─────────────────────────────────────────────────────────────────┘

START
  │
  ├─→ [PvE Expedition]
  │     │
  │     ├─→ Rewards: resources, intel, keys
  │     ├─→ Research unlock (keys → research points)
  │     ├─→ World event trigger (chain completion)
  │     └─→ Region intel (POI discovery)
  │
  ├─→ [Research Tree]
  │     │
  │     ├─→ Identity tags (PvE specialist / PvP raider / Economy)
  │     ├─→ Unlock PvP capabilities (raid bonuses)
  │     ├─→ Unlock PvE scaling (expedition difficulty)
  │     ├─→ Economy multipliers (production, market)
  │     └─→ Blocks other branches (mutually exclusive)
  │
  ├─→ [PvP Raid]
  │     │
  │     ├─→ Explicit losses: units, morale, fatigue
  │     ├─→ Explicit gains: loot, region pressure, intel
  │     ├─→ Alliance score contribution
  │     ├─→ Region dominance impact
  │     └─→ Temporary debuffs (fatigue → reduced PvE efficiency)
  │
  ├─→ [Region Control]
  │     │
  │     ├─→ Dominance threshold → economy governor
  │     ├─→ Production multipliers (controlled region)
  │     ├─→ Market fee reduction
  │     ├─→ PvE spawn rarity boost
  │     └─→ Alliance territory expansion
  │
  ├─→ [Market Settlement]
  │     │
  │     ├─→ Resource trading (PvE → economy)
  │     ├─→ Fee sink (region control affects fees)
  │     ├─→ Alliance treasury contribution
  │     └─→ Economic identity validation
  │
  ├─→ [Alliance Governance]
  │     │
  │     ├─→ Internal conflicts (resource allocation)
  │     ├─→ Alliance-wide decisions (sacrifice mechanics)
  │     ├─→ Treasury investment (research / war / economy)
  │     ├─→ Alliance-wide debuffs (bad decisions)
  │     └─→ Political identity (governance style)
  │
  ├─→ [Season Dominance]
  │     │
  │     ├─→ Conquest points (PvP + PvE + Alliance)
  │     ├─→ Region control → season score
  │     ├─→ Alliance ranking
  │     └─→ Permanent unlocks (relics, world history)
  │
  └─→ [Season Legacy]
        │
        ├─→ Permanent unlocks (next season)
        ├─→ Relics (persistent bonuses)
        ├─→ World history entries
        └─→ Player archetype record

END → NEXT SEASON (with legacy)
```

## Step-by-Step Description

### 1. PvE Expedition

**Purpose**: Primary resource and progression faucet.

**Inputs**:
- Player research unlocks (determines available tiers)
- Region control (affects spawn rarity)
- World events (modify loot tables)

**Outputs**:
- Resources (wood, clay, iron, food)
- Intel (region information)
- Keys (unlock higher tier expeditions)
- Research points (unlock research tree nodes)

**Module**: `game/mvp/pve_expedition_mvp_v1.py`
**Config**: `game/pve/state_machine_v1.json`, `game/mvp/rewards_v1.json`

**Connection to Research**:
- Keys from expeditions unlock research nodes
- Research unlocks higher tier expeditions

**Connection to PvP**:
- Intel from expeditions reveals enemy positions
- Resources fund PvP unit production

**Connection to Region**:
- Expedition completion discovers POIs
- POI control grants region bonuses

### 2. Research Tree

**Purpose**: Player identity and capability definition.

**Inputs**:
- Keys from PvE expeditions
- Research points from expeditions
- Alliance treasury investment

**Outputs**:
- Identity tags (PvE specialist, PvP raider, Economy builder)
- PvP capability changes (raid bonuses, unit unlocks)
- PvE scaling (expedition difficulty multipliers)
- Economy multipliers (production, market efficiency)
- Blocks other branches (mutually exclusive choices)

**Module**: `game/config/research_tree_v1.json`
**Extension**: Add `identity_tags`, `blocks_branches`

**Connection to PvP**:
- Research unlocks raid bonuses
- Research blocks certain PvP strategies (trade-off)

**Connection to PvE**:
- Research scales expedition difficulty
- Research unlocks expedition tiers

**Connection to Economy**:
- Research provides production multipliers
- Research affects market efficiency

### 3. PvP Raid

**Purpose**: Direct conflict with explicit consequences.

**Inputs**:
- Research unlocks (raid bonuses)
- Region control (defense bonuses)
- Alliance support (reinforcements)

**Outputs**:
- Explicit losses: units, morale, fatigue
- Explicit gains: loot, region pressure, intel on enemy
- Alliance score contribution
- Region dominance impact
- Temporary debuffs (fatigue affects PvE efficiency)

**Module**: `game/mvp/pvp_raid_mvp_v1.py`, `game/mvp/raids.py`
**Extension**: Add consequences export `game/out/pvp_consequences.json`

**Connection to Region**:
- Successful raids increase region pressure
- Region pressure → dominance threshold

**Connection to Alliance**:
- Raid success contributes to alliance score
- Alliance coordination affects raid outcomes

**Connection to Season**:
- Raid victories contribute to conquest points
- Conquest points → season dominance

### 4. Region Control

**Purpose**: Territorial control with economic benefits.

**Inputs**:
- PvP raid success (region pressure)
- PvE POI discovery (region intel)
- Alliance coordination (territory expansion)

**Outputs**:
- Dominance threshold → economy governor
- Production multipliers (controlled region)
- Market fee reduction
- PvE spawn rarity boost
- Alliance territory expansion

**Module**: `game/world/region_effects_v1.py` (new)
**Export**: `game/out/region_effects_snapshot.json`

**Connection to Economy**:
- Region control → production multipliers
- Region control → market fee reduction

**Connection to PvE**:
- Region control → PvE spawn rarity boost
- POI control → expedition bonuses

**Connection to Alliance**:
- Territory expansion → alliance power
- Region control → alliance objectives

### 5. Market Settlement

**Purpose**: Resource economy and fee sink.

**Inputs**:
- Resources from PvE expeditions
- Region control (affects fees)
- Research unlocks (market efficiency)

**Outputs**:
- Resource trading (PvE → economy)
- Fee sink (region control affects fees)
- Alliance treasury contribution
- Economic identity validation

**Module**: `game/mvp/market_settlement_mvp_v1.py`
**Export**: `game/out/market_snapshot.json`

**Connection to Alliance**:
- Market fees → alliance treasury
- Economic identity → alliance role

**Connection to Region**:
- Region control → market fee reduction
- Market activity → region economy

### 6. Alliance Governance

**Purpose**: Political entity with internal dynamics.

**Inputs**:
- PvP raid results (alliance score)
- Market activity (treasury contribution)
- Region control (territory expansion)

**Outputs**:
- Internal conflicts (resource allocation)
- Alliance-wide decisions (sacrifice mechanics)
- Treasury investment (research / war / economy)
- Alliance-wide debuffs (bad decisions)
- Political identity (governance style)

**Module**: `game/mvp/alliances.py`, `game/mvp/alliance_wars.py`
**Extension**: `game/alliance/governance_v1.py` (new)

**Connection to Season**:
- Alliance ranking → season dominance
- Alliance decisions → permanent unlocks

**Connection to PvP**:
- Alliance coordination → raid bonuses
- Alliance conflicts → internal PvP

### 7. Season Dominance

**Purpose**: Competitive season with permanent legacy.

**Inputs**:
- PvP conquest points
- PvE completion scores
- Alliance ranking
- Region control

**Outputs**:
- Conquest points (PvP + PvE + Alliance)
- Region control → season score
- Alliance ranking
- Permanent unlocks (relics, world history)

**Module**: `game/mvp/season_dominance.py`, `game/mvp/season_v1.py`
**Extension**: `game/season/season_export_v1.py` (add legacy)

**Connection to Legacy**:
- Season results → permanent unlocks
- Season results → relics
- Season results → world history

### 8. Season Legacy

**Purpose**: Permanent memory across seasons.

**Inputs**:
- Season dominance results
- Player achievements
- Alliance history

**Outputs**:
- Permanent unlocks (next season)
- Relics (persistent bonuses)
- World history entries
- Player archetype record

**Module**: `game/season/season_export_v1.py` (extend)
**Export**: `game/out/season_legacy.json`

**Connection to Next Season**:
- Legacy unlocks → starting advantages
- Relics → persistent bonuses
- World history → narrative context

## Module Mapping

| System | Module | Config | Export |
|--------|--------|--------|--------|
| PvE Expedition | `game/mvp/pve_expedition_mvp_v1.py` | `game/pve/state_machine_v1.json` | `game/out/pve_last_run.json` |
| Research Tree | `game/config/research_tree_v1.json` | (extend with identity_tags) | (via player state) |
| PvP Raid | `game/mvp/pvp_raid_mvp_v1.py` | `game/mvp/raids.py` | `game/out/pvp_last_raid.json` |
| Region Control | `game/world/region_effects_v1.py` | (new) | `game/out/region_effects_snapshot.json` |
| Market | `game/mvp/market_settlement_mvp_v1.py` | `game/mvp/market.py` | `game/out/market_snapshot.json` |
| Alliance | `game/mvp/alliances.py` | `game/alliance/governance_v1.py` | (via alliance state) |
| Season | `game/mvp/season_dominance.py` | `game/mvp/season_v1.py` | `game/out/season_export.json` |
| Legacy | `game/season/season_export_v1.py` | (extend) | `game/out/season_legacy.json` |

## Player Journey Example

1. **Day 1**: Player runs T1 expedition → gets keys → unlocks research node "PvE Specialist"
2. **Day 2**: Research unlocks T2 expeditions → runs T2 → gets intel on enemy region
3. **Day 3**: Uses intel to raid enemy → gains region pressure → unlocks region control
4. **Day 4**: Region control grants production multiplier → trades resources on market
5. **Day 5**: Market activity funds alliance treasury → alliance invests in research
6. **Day 6**: Alliance research unlocks → player gets PvP bonuses → more successful raids
7. **Day 7**: Raid victories → conquest points → season dominance → permanent unlock

## Key Principles

1. **Every action has a consequence**: PvE → Research → PvP → Region → Economy → Alliance → Season
2. **Identity matters**: Research choices define player archetype
3. **Trade-offs are explicit**: Research branches are mutually exclusive
4. **PvP must hurt**: Explicit losses (units, morale, fatigue) balance gains
5. **Region control = economy**: Dominance grants economic benefits
6. **Alliance is political**: Internal conflicts and sacrifices create drama
7. **Season has memory**: Permanent unlocks and relics persist across seasons
