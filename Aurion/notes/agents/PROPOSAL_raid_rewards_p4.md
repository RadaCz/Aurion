<!-- MIRROR — auto-copied from .agents/fable/PROPOSAL_raid_rewards_p4.md — DO NOT EDIT HERE, edit the source. This mirror is regenerated at the end of every round. -->
<!-- Source of truth: Aurion/.agents/fable/PROPOSAL_raid_rewards_p4.md (gitignored) -->

# PROPOSAL — P4 raid rewards: trivial loot + zero commander XP

**Status: DRAFT FOR REVIEW. Nothing implemented. Numbers only, no code.**

## Finding 1: loot is a rounding artifact, not a reward, for most of the game

`battle_v1.py:1009` — `loot_percent` defaults to **30 basis points (0.30%)**
of the defending village's stockpile per resource, and no world profile
overrides it. Real numbers at that rate:

| Defender's stockpile of one resource | Loot taken today (30bp) |
|---|---|
| 300 | **0** |
| 700 | 2 |
| 1200 | 3 |

Any early-game defender (which is most raid targets in the first hour — the
resource bar honesty fix earlier today showed real early stockpiles in the
low hundreds) rounds to **0 or 1** per resource. "Loot 1 od each" isn't a
tuning quirk, it's the deterministic output of this formula at realistic
input sizes. There's already a designed ceiling for this exact knob:
`max_loot_percent` defaults to 100bp (1.0%) and the code already clamps
`loot_percent` to it — so the range 30→100bp is not a new mechanic, it's
already-built headroom nobody used.

**Proposed default: raise `loot_percent` from 30bp to ~80bp** (still under
the existing 100bp ceiling, so no code change needed beyond the one config
number). At 80bp: 300→2, 700→5, 1200→9 — small early, meaningfully bigger
as a target's stockpile grows, same shape as today just not rounding to
zero. This is a single tuned constant (CLAUDE.md's own bar for a
conservative call), but you asked to approve it explicitly, so: approve /
propose a different number / decline.

## Finding 2: raiding never grows the commander — only expeditions do

Grepped `raids.py::resolve_raid` (the real raid-resolution function) and
`battle_v1.py` end to end: **zero mentions of hero or xp**. A raid win
changes resources and combat state only. The commander's whole role in
combat today is: exists, maybe has gear, contributes a damage multiplier —
but winning fights never grows them. Only `first_blood_reward_v1.py` grants
hero XP (25, one-time, first raid only) — every raid after that grants 0.
This directly undercuts P3's own ask ("commander real role + progression")
— there is no progression loop through the game's most repeated action.

**Proposed default: a small, deterministic hero XP grant on every raid WIN**
(not on loss — losing shouldn't teach nothing, but "you get XP either way"
cheapens the win/loss distinction). Anchor to the existing precedent
(first-blood's 25 XP for the *first* raid) at a smaller ongoing scale —
**+5 hero XP per raid win**, deterministic (no RNG), computed the same
place `loot` is computed in `battle_v1.py` so it rides the same code path
and report field first_blood already uses (`combat_outcome`'s existing
`hero_xp` line in the feed — no new UI surface needed, it already renders
first-blood's XP the same way).

## What I need from you

Pick per finding: approve the proposed number, name a different one, or say
"not now, park it" — same as Variant A. I will not touch `battle_v1.py`
until at least one of these is answered (it's the same "tangled,
heavily-tested chokepoint" CLAUDE.md flags — any change there gets the full
authority-map + golden-safe rigor regardless of how small the number is).
