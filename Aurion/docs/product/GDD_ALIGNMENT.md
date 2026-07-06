# GDD v2.0 — Alignment with codebase

> **Source:** GDD v2.0 (Persistent strategy, deterministic tick, DAO governance)  
> **Platform today:** Web `aurion_web/play.html` (canonical) · Telegram twin secondary  
> **Principle:** Backend often exists; **player does not see it** until UI + flow expose it.

Legend: **C** coded+tested · **P** partial/backend · **U** UI stub · **—** deferred/not wired

| GDD section | Status | Where in repo | Player-visible today |
|-------------|--------|---------------|----------------------|
| **Tick time (no wall clock truth)** | C | `game/mvp/tick_runner`, `aurion_core` | Tick in HUD |
| **Village + resources + queues** | C | `game/mvp`, build/train commands | Village tab |
| **Map + territory + scout/raid** | C | `map_guidance`, travels, `target_deck`, `world.js` | Map tab: deck payload buttons, marches, guide tile |
| **Frakce (Ferrogoth, …)** | C | faction on REGISTER, content JSON | Faction badge + economy tooltip (HUD + village + map) |
| **Gear → squad transform** | C | `unitgear`, items, salvage/craft suggestions | Army tab: gear roles + salvage/craft chips → flow |
| **Hero (multiplier, not DPS)** | P | `heroes.json`, awaken flow | Army hero section + spell count / deferred chip |
| **Deterministic combat PvE/PvP** | C | combat resolver, battle reports, `aurion_web/js/combat.js` | Tactic picker, defense panel, replay viewer in Reports |
| **Loot, dungeons, rifts** | C | dungeon_raid, expeditions, `expedition.js` | Map POI + text expedition modal + key HUD + tactic dungeon entry |
| **Blueprints + crafting + shards** | C | craft/salvage suggestions, items.json | Army chips + village inspector `village-gear-flow-link` |
| **Magic / spellbook** | P | spells in combat, cooldowns on hero | Army tab: read-only spell list + count chip |
| **Mafia / shadow ops** | C | mafia visibility, extort commands | Attention rail: branch cards + active ops |
| **Research trees** | C | RESEARCH_START wired | Village tab: research chip + panel via `research_surface` |
| **DAO governance** | P | governance routes, season buffs | Attention rail gov chips + vote modal (no full tab) |
| **P2E / wallet** | P | ledger sim, gates only | Deferred |
| **Dome-in-crater world** | P | world seed, regions | Map only |
| **Alliance large-scale** | P | alliance war actions, season surface | Season strip + gov rail; no diplomacy panel |

## MVP vs GDD (honest)

The GDD describes the **full organism**. Current product goal (ROADMAP):

1. **One golden loop** fun in 15 min (village → squad → map → scout → raid → loot)
2. **Surface** season, hero, gear hints (Phase 4 — started)
3. **Portal + Studio** as second product
4. **Frakce, gear squads, magic, mafia** — expose progressively after loop is fun

## Next GDD-aligned UI (priority)

| Priority | GDD mechanic | UI work |
|----------|--------------|---------|
| P0 | Squad = villagers + gear | Gear role labels on army cards (not just militia count) |
| P0 | Hero leads squads | Hero panel: squads led, awaken CTA, XP from reports |
| P0 | Quest rail readable | Active quest + next preview via i18n keys (no raw `t2_*` ids) | ✅ shell quest rail |
| P1 | Frakce identity | Faction badge + economy modifier tooltip on village |
| P1 | Blueprint/craft loop | Inspector link from hero gear → craft when suggestion active | ✅ craft/salvage chips + `village-gear-flow-link` |
| P2 | Magic spellbook | Read-only spell list on hero | ✅ `hero-spell-list` |
| P2 | Mafia ops | Attention rail when mafia event active | ✅ `mafia_surface` + rail |
| P3 | DAO | Governance tab when Phase 6 |

## Architectural alignment (already correct)

- Commands → tick → events → reports (see `docs/GDD_INTERFACE_LOCK.md`)
- No `datetime.now()` in truth path
- Rollback / proof / golden baseline tests

Do **not** rebuild backend for GDD gaps until play shell exposes what exists.

**v10 wiring audit:** see [COMBAT_TACTICS_SPEC.md](COMBAT_TACTICS_SPEC.md) · [BACKEND_FRONTEND_GAP.md](BACKEND_FRONTEND_GAP.md) · tasks in [IMPLEMENTATION_TODO_v10.md](IMPLEMENTATION_TODO_v10.md) · prior [v9](IMPLEMENTATION_TODO_v9.md).
