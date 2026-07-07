# GAME FEEL ALPHA — live browser evidence (2026-07-07)

Preview `aurion` (:8099, real stack, 3 s ticker), fresh guest (entry skipped),
storage cleared. Screenshots (embedded in session transcript; tool cannot export
files): village fields ring desktop, battlefield replay desktop, battlefield 390×844.
DOM assertions below are the durable evidence.

## P0 individual fields
- `quick/build?building=crop_field&slot=14` → only ring slot 14 gains Lv1.
- DOM: `field-slot-14` label "Crop Field #2 Lv1 +20/tick"; `field-slot-13` still
  "Crop Field #1 · Build"; inspector title "Crop Field #2"; aggregate crop_field=1.
- Reload preserves identity (truth in villages.json `field_slots`).

## P2 squad preview
- Modal shows unit cards `squad-unit-militia`/`squad-unit-archer` (icon, role,
  ⚔/🛡/❤ stats, send/home counts).
- Enemy estimate before scout: `data-known="false"` "Enemy force unknown — scout
  to estimate." After scout: "Enemy force: weak (scouted) · 5 Militia".
- Outmatched-why: "⚠️ They outmatch you: you'd send 2 militia, the gate opens
  around 4. Train more first."

## P3 tactic stance
- AGGRESSIVE_PUSH → "⚔️ Aggressive stance · +5% dmg, -3% def" (real modifiers).
- Switching to AMBUSH_SCREEN flips to `stance-mobile` "🌪️ Mobile stance · +4% dmg,
  -4% def" — the panel visibly changes; resolver truly consumes these phase_mods
  (battle_v1 tactic tests).

## P4 battlefield replay
- After a real raid: arena opens with attacker/defender group cards, count bars,
  morale bars, phase chip, play/pause, scrub, 1×/2× speed.
- Frame stepping truth (scrub 0→2): Approach 4v4 morale 96% → Clash atk×4/def×3
  morale 92% → Morale atk×3/def×3 morale 88%. Victory + loot shown result-first;
  turn list stays as proof below; "View battle report" CTA at bottom.
- Mobile 390: arena 312 px wide, fits, no overflow; 360 village: all 18 slots fit.

## P5 commander
- `commander-card` `data-state="dormant"`: "🛌 Commander — Not yet awakened —
  your troops march without a commander." No fake combat promise.

## P6 tick liveness
- Header chip `tick-pulse`: "⏱ tick 159 · next in ~5s" → 13 s later, ZERO clicks:
  "⏱ tick 162 · next in ~4s" (tick advanced alone; countdown from measured EMA
  cadence, UI-only). Stall state renders red "paused" chip; ticker error banner
  now leads with human copy, raw code in tooltip.

## Hygiene
- Raw-code sweep of visible DOM: none (COMMAND_*/bad_origin/missing_village/
  unknown_event_type absent).
- Console errors: 0. Failed requests: 0.
- Golden loop gate ×2: byte-identical PASS. Golden baselines green after the
  field_slots truth addition.
