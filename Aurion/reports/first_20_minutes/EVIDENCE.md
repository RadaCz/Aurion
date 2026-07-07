# FIRST 20 MINUTES — live browser evidence (2026-07-07)

Environment: preview `aurion` (:8099, real single-origin stack, 3 s ticker),
fresh guests via `play.html?onboard=1`, storage cleared before each run.
Screenshot note: PNG captures were taken with the preview tool at the founding
scene (1280×800), the battle-preview modal, the battle replay + result-first
report, faction choice (390×844) and founding (360×800); they are embedded in
the session transcript. This environment cannot export them as files — the DOM
assertions below are the durable evidence.

## P0 entry flow (guest_00003, desktop)

| Check | Result |
|---|---|
| Entry shows before any session | `entry-step-identity` visible, `S.sess` null, "Step 1 of 4 / Who leads this march?" |
| Faction cards | 5 cards (humans/ferrogoth/sylvan/astra/nocturna), each name + fantasy + concrete bonus ("+15% iron · opens with an iron stockpile") |
| Doctrine cards | 3 (Shield/Spear/Wind), each mapping to a real defense tactic |
| Founding scene | why-here + threat warning + doctrine-flavored build advice, sun/emblem art, one gold CTA |
| Choices persisted | players.json: `nickname "Radek Test"`, `faction_id "sylvan"`, `default_defense_tactic "PIKE_WALL"`; header chip "Sylvan — Greenbuilders" |
| Reload does not repeat | same player restored, no overlay |
| Skip path | `entry-skip` on every step → beta/start defaults (guest fallback) |
| Mobile 390×844 / 360×800 | no horizontal overflow, cards fit, Found button ≥44 px; founding completed at 360 (guest_00004) |

## P1 first conflict (guest_00003)

| Check | Result |
|---|---|
| Named threat | deck `npc_camp_5_0` → `threat_name "Ironfang Marauders"` (deterministic), map tile badge "🏴 Ironfang Marauders", banner headline |
| Why fight | banner: threat name + loot estimate in deck stakes; founding scene pre-seeds "bandit camps will come for your grain" |
| Honest outmatched copy | after scout: `action_reason "outmatched"` → "Ironfang Marauders outmatches you — train to ~3 militia, then strike (5\|0)" + Train militia CTA (was: "scout to reveal" on a revealed camp) |
| Prepare → window opens | trained to 4 militia → deck flips `raid / ready` |
| First combat | modal "Ready to raid" → Launch raid → resolved defeat (high-risk was announced), feed "⚔️ Raid ❌ defeat (defenders held), losses 2 militia · survived 2 militia" |
| No dead-end | defeat report CTA: "Train 3 more militia" |

## P2 battle presentation (guest_00003)

Pre-battle modal (testids `army-mission-*`): title "🏴 Ironfang Marauders",
readiness "Reinforce the squad"→"Ready to raid", squad power, Risk "High risk",
Expected losses "heavy casualties", travel time, expected outcome, loot preview,
tactic cards, CTAs = one gold mission action (Scout →/Train militia/Launch raid)
+ "⏳ Wait". Post-battle: replay viewer (turn-by-turn approach/clash/morale,
winner, tactics) + result-first card: verdict "Defeat" first, chips "−2 militia",
summary "Losses: 2 militia · Survived: 2 militia", next-action CTA, proof behind
`<details>`. Raw-code sweep of the whole DOM: no COMMAND_*, bad_origin,
missing_village, client_request_id anywhere in visible UI.

## Console / network

0 console errors, 0 failed requests across the whole pass (both fresh guests).
