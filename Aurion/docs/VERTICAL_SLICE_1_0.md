# Aurion Game – Vertical Slice 1.0 (Player-First)

Vertical Slice 1.0 is the first real game a new player experiences.

The Aurion engine may already contain additional systems (DAO, wallet, shop, advanced magic, etc.).
Vertical Slice 1.0 defines what is visible, teachable, and fun in the first 2–4 hours.

This document is a player journey contract.

## Core fantasy
Build a village, train a small force, choose tactics, watch combat replays, and earn your first progression drops from nearby PvE.

## What is enabled in Vertical Slice 1.0
- Registration, spawn, and basic village loop
- Core buildings and training for two starter units
- One hero with basic stats and one obvious growth path
- PvE: NPC camp and one dungeon tier
- Combat replay and tactical choice
- Salvage to shards to craft loop for early items

## What is hidden in Vertical Slice 1.0
These systems may exist in the engine but are not shown to first-session players:
- DAO governance UI and proposal actions
- Wallet and external crypto features
- NFT or power-item marketplace
- Advanced magic progression, large spell catalogs, and complex alchemy
- High-tier dungeons and season endgame screens

## First session script (2–4 hours)
1. Open miniapp
2. Register: player name, village name, faction, spawn tile
3. Build Farm level 1
4. Train 3 militia
5. Attack one nearby NPC tile and open the battle replay
6. Loot a basic item, salvage it, and craft one simple upgrade
7. Enter dungeon tier 1 if available, then read the report — see [EXPEDITION_DUNGEON_SPEC.md](docs/product/EXPEDITION_DUNGEON_SPEC.md) for hero expedition → key → dungeon flow
8. End session with one clear goal for next time: upgrade Farm and try a different tactic

## Success criteria
Vertical Slice 1.0 is considered successful if a new player can:
- Create a village in under 60 seconds
- Complete one battle and watch one replay within 10 minutes
- Perform one salvage and one craft action within the first hour
- Understand one short-term goal (next building or next fight) without reading external docs
