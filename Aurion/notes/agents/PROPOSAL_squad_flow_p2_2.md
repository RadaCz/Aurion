<!-- MIRROR — auto-copied from .agents/fable/PROPOSAL_squad_flow_p2_2.md — DO NOT EDIT HERE, edit the source. This mirror is regenerated at the end of every round. -->
<!-- Source of truth: Aurion/.agents/fable/PROPOSAL_squad_flow_p2_2.md (gitignored) -->

# PROPOSAL — P2.2 squad-flow cleanup (Army screen)

**Status: DRAFT FOR REVIEW. Nothing implemented. Do not touch code until approved.**

## What's actually there today (re-verified precisely, not from memory)

The Army screen has, top to bottom:

1. **Roster panel** — `SQUAD_UNITS` list (militia/archer) with live +/- controls,
   showing "at home" / "on march" counts. This is an INTERACTIVE picker: it
   sets `S.selectedSquad`, which feeds the raid-troop-count payload when the
   player later picks a raid target on the map. Its own CTA: **"Go to map."**
2. **🛠️ Armory drawer** (collapsed by default) — inside: Hero Gear panel,
   then **Squad Workshop**, which is:
   - a craft box (spend resources → mint unit gear, instant)
   - a gear list to select a kit
   - a `squadWsSquadRow` — this is **NOT interactive**, it's a read-only row
     of chips showing how many geared units of each type already exist
     (`proj.squad.gear_items`)
   - its own CTA: **"Equip"** (if a kit is selected) or **"Go to battle"**
     (if not)

So there is exactly **one** real troop-count picker (roster), not two. The
confusion isn't duplicate controls — it's:

- **Two different "next step" CTAs** competing for the player's eye on one
  screen ("Go to map" at the top, "Equip"/"Go to battle" inside the drawer),
  answering two different questions (send troops I already have? / go craft
  gear first?) without the screen ever saying which one comes first.
- **The word "squad" means two different things** in two places 40px apart:
  the roster's raid-troop selection, and the Workshop's geared-unit
  inventory summary. A player has no reason to know these aren't the same
  concept.
- **The pipeline order is implicit.** The intended sequence (per the existing
  in-code framing hint, `squad_workshop.js:377-382`: "Barracks = base units,
  Forge = gear units") is recruit → optionally gear up → raid. Nothing on
  screen enforces or visually sequences that — a fresh player can equally
  well hit either CTA first.

## What I am NOT proposing

Not merging the roster picker and the Workshop's squad row into one control —
they operate on genuinely different things (raid troop selection vs. a
craft/equip flow) and forcing them into one UI would likely make it *worse*,
not clearer, and risks breaking the underlying `S.selectedSquad` vs.
`SQUAD_WS_STATE` state split, both of which other code depends on.

## Recommended direction

**A. One clearly-primary CTA, contextual.** Instead of two always-visible
CTAs ("Go to map" always shown at the roster; "Equip"/"Go to battle" always
shown in the drawer), make the roster's CTA read the drawer's state:
- If gear is equipped and ready → roster CTA says "Raid with your squad →"
  (single dominant gold button).
- If a craftable/equippable gear kit exists and nothing is equipped yet →
  roster CTA becomes a secondary/outline button, and a one-line nudge appears
  above it: *"Gear up first? → Armory"* (opens the drawer). This uses
  existing data (`proj.available_gear`, `SQUAD_WS_STATE.selectedGear`) — no
  new state.
- The drawer's own internal CTA stays as-is (it already contextually
  switches between Equip/Go-to-battle) — it's the roster's outer CTA that
  needs to stop pretending the drawer doesn't exist.

**B. Rename to kill the word collision.** `squadWsSquadRow`'s chip row
becomes "Equipped units" (not "Squad") in its heading/i18n key — a small,
purely-copy change that removes the two-things-called-squad problem without
touching any control.

**C. Leave the roster's own +/- picker exactly as it is.** It already works,
has no complaint attached to it specifically, and re-architecting it isn't
what "naráz" was about.

## Scope if approved

- `army.js`: roster CTA becomes conditional (2 render branches instead of 1
  static button); reads `SQUAD_WS_STATE`/`proj` already computed for the
  drawer (no new data plumbing).
- `squad_workshop.js` / i18n: one heading string renamed.
- New i18n keys: `army.gearUpNudge` (EN/CS), `army.raidWithSquadCta` (EN/CS).
- Failing-first tests: static-source contract asserting the roster CTA reads
  drawer state, i18n keys exist both locales — same pattern as today's
  `test_army_unlock_card_honest_v1.py`.
- Live DOM verify: fresh guest with a craftable gear kit sees the nudge;
  after equipping, the roster CTA flips to the dominant raid button.

## What I need from you

Approve A+B as-is, ask for a different direction, or say "not now" — any of
the three is fine and I won't start until one of them lands.
