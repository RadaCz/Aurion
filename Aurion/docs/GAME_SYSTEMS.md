# Game systems — depth plan (concrete mechanics, no lore)

_Problem: the core loop is "build everything → raid a camp" with no interesting decisions → feels basic. Fix: add systems that force TRADE-OFFS. A good system = a choice with no obviously-correct answer. Each builds on engine pieces that already exist._

Priority order (impact × how much it builds on existing code):

## 1. Faction Doctrines — strategy from turn 1  ← BUILDING NOW
Today the 5 factions are just "+5% one resource" (a non-choice). Make each a distinct **playstyle** the player commits to at spawn:
- **Ferrogoth** (iron/war): starts with extra troops + stronger production of iron; the aggressor.
- **Sylvan** (wood/expansion): faster, cheaper economy; the builder.
- **Astra** (food/population): bigger starting workforce + food edge; the tall economy.
- **Nocturna** (clay/raider): extra starting resources + storage; the opportunist.
- **Humans**: balanced generalist (no spikes, no holes).
Decision created: *what kind of game am I playing* — from the first click.
Builds on: `production_engine` faction_bonuses (already hooked) + spawn package in `tick_runner` REGISTER.

## 2. Farm-list archetypes + regional Heat — push-your-luck raiding
The map now has 13 varied camps, but they all raid the same. Give them archetypes with real trade-offs (data already exists in `npc_camps_v1.json`: per-variant loot/troops/cooldown):
- **Caravan**: weak, rich, short cooldown — but loot shrinks the more you hit the region.
- **Fort / Stronghold**: tough, needs a real army, big one-time loot, long cooldown.
- **Hideout**: defense *scales up* each time you farm it → diminishing returns, forces you to spread out.
Plus **Heat**: each raid raises regional heat → camps reinforce (harder) but drop more loot; heat decays when you rest.
Decision created: *which targets, when to push, when to cool down, scout or gamble*.
Builds on: npc camps (done), `npc_camps_v1` variants, `scout_intel_v1`, poi cooldowns.

## 3. Living population — one resource ties economy + army
Engine already has a villager pool where "villagers are real, death hurts" (`villager_pool.py`). Surface it as the central tension:
- Villagers are your workforce **and** the source of soldiers. Training pulls them off production.
- Losing battles wounds/kills villagers → your economy dips → recovery cost.
- Population regenerates, gated by food.
Decision created: *economy vs army vs reserve* — every tick.
Builds on: `villager_pool`, worker allocation, food.

## 4. Research as a committed path — can't have everything
Tech tree with mutually-exclusive early branches (Economy / War / Intel) you can't all take, so research is a strategic commitment, not a checklist.
Builds on: `research_tree_v1`, `research_effects_v1`.

---

## How they interlock — the game "builds itself" from these loops

The point isn't 4 isolated features; it's that they **feed each other**, so gameplay
emerges from their interaction (the owner's "skládá se sama organicky"). The web:

```
        FACTION DOCTRINE  (your identity)
          │ shapes economy        │ shapes how you raid
          ▼                       ▼
   POPULATION / ECONOMY ◄──────► FARM-LIST + HEAT
   (#3 villagers = workers        (#2 push-your-luck raids)
    AND soldiers)                 │ loot feeds economy
          │ soldiers cost          │ losses cost population
          │ workers                ▼
          └────────────► RESEARCH PATH (#4)
                         unlocks economy / war / intel — a commitment
```

Concrete feedback loops (each is a decision with no free lunch):
- **Faction → everything.** Nocturna (Hoarders) wants the Farm-list+Heat loop (more raid
  loot); Astra (Sunfed) wants Population/tall economy; Ferrogoth (Ironclad) wants early war.
  Your turn-1 pick biases which loops pay off → different games. *(Faction #1 shipped; the
  bias hooks land as #2/#3 ship.)*
- **Raiding ↔ Population.** Raids need soldiers; soldiers are villagers pulled off production;
  losing a raid wounds villagers → your economy dips. So "how hard do I farm?" trades economy
  vs army vs risk.
- **Heat ↔ World.** Raiding raises regional Heat → camps reinforce (the world pushes back —
  emergent pressure, no scripted "you got attacked") but loot grows. Resting cools it.
- **Research = the commitment** that tilts you toward one loop (economy / war / intel), so two
  players with the same faction still diverge.

Build order so the web closes fastest: **#1 Faction (done) → #2 Farm-list+Heat → #3 Population
→ #4 Research.** Each adds an edge to the graph above.

---
Each ships as: engine logic + tests (deterministic) first, then surfaced in the UI. No system ships half-wired — if it's not surfaced, it's not done.
