# First 15 Minutes — Game Session Script (Patch 724)

A designed first session. If a new player follows this, the core loop should
feel like a game, not a demo. Each step names the surface that makes it work.

| Min | Player does | Should see | Surface |
|-----|-------------|-----------|---------|
| 0–1 | Open Portal, click Play Now, Beta Start | A village on a map | beta/start → village_id |
| 1–3 | Read the village panel | Resources, production/tick, storage caps, suggested action | village_state_hint.production + village_panel.suggested_action |
| 3–5 | Click the suggested action (build/upgrade) | A build queue with a finish tick | village_panel.sections (village_panel_build_v2) |
| 5–6 | Read the Last Action Report | "What happened + next hint" | /last_action_report (summary + next_hint) |
| 6–8 | Open the map, click a nearby tile | Fog-of-war state + a travel/claim CTA + map guidance | tile_explain (seen/scanned/actions/map_guidance) |
| 8–10 | Start research | Research options with cost + duration, a finish tick after start | village_state_hint.research |
| 10–12 | Send an expedition into a dungeon | A readable dungeon report (summary, next hint) | EXPEDITION_START → last_action_report |
| 12–14 | Check the report journal | A chronological list of what happened | tools/report_journal_v1 over the workdir |
| 14–15 | Open Export Proof | Content-addressed proof of the world (snapshot/map/economy hashes) | /api/game/export |

## Success criteria

- The player never sees a raw error, a Python `None`, or an unexplained hash in
  the UI.
- Every high-signal action produces a Last Action Report with a `next_hint`.
- The map gives a reason to expand (recommended target + reason codes).
- Closing and reopening the build keeps the player's progress (file-based save).

## What is intentionally shallow (see KNOWN_LIMITATIONS_ALPHA.md)

PvP is a basic resolver, DAO is a basic param vote, Studio payments are stubbed,
Hero/Mafia/Research are wired but shallow. None of these block the first session.
