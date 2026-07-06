# Game Manual Tester Scenario (Patch 729)

For a human tester. Play for ~15 minutes and tell us where you got confused.

## Before you start
- Game server running on port 8098 (see OPERATOR_RUNBOOK_ALPHA.md).
- Open: http://127.0.0.1:8098/  (or the Portal at 7070 → Play Now).

## Do this, in order
1. Click **Beta Start**. You should land in a village on a map.
2. Look at your village. Can you tell, without help:
   - how much wood/clay/iron/food you have?
   - how fast they grow?
   - what the game suggests you do next?
3. Do the suggested action (build or upgrade something).
4. Open the **Last Action Report**. Does it explain what happened in plain words?
5. Open the **map**. Click a nearby tile. Is it clear how to travel/claim?
6. Start a **research**. Can you see how long it takes?
7. Send an **expedition** into a dungeon. Is the result readable?
8. Open **Export Proof**. (You don't need to understand the hashes — just that
   it exists.)

## Tell us
- Where did you get stuck or confused? (most useful)
- Did anything not do what you expected?
- Did any screen feel empty, broken, or full of jargon?

## Do NOT report these (they are intentionally not finished)
PvP depth, DAO governance UI, real Studio payments, Hero/Mafia/Research depth.
Full list: `reports/KNOWN_LIMITATIONS_ALPHA.md`.

## How to file it
Drop a JSON file into `reports/alpha_feedback/` (schema in that folder's README),
or just write it in plain text and send it over.
