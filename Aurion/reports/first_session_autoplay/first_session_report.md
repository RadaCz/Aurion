# Aurion First Session Autoplayer v1

Verdict: `FIRST_SESSION_PLAYABLE`
Score: `100` / 100
Player: `guest_00001`
Spawn: `0,0`

## Steps

- `PASS` **start_works** — beta/start status=200 player_id=guest_00001 (+10)
  - Player meaning: A new player can start without operator help.
- `PASS` **village_visible** — profile status=200 registered=True (+10)
  - Player meaning: The player has a visible village/account surface.
- `PASS` **resources_visible** — resources wood/clay/iron/food visible (+10)
  - Player meaning: The player sees the basic economy immediately.
- `PASS` **next_action_visible** — village panel exposes suggested_action (+10)
  - Player meaning: The game recommends a concrete next action.
- `PASS` **build_command_works** — VILLAGE_BUILD_START status=200 ok=None status_text=ok (+10)
  - Player meaning: The first village action can be executed through the public API.
- `PASS` **visible_feedback_after_build** — last_action_report after build: summary+next_hint+reason_code+state_delta present (+10)
  - Player meaning: The player receives readable feedback after building.
- `PASS` **map_loads** — map status=200 tile_count=441 (+10)
  - Player meaning: The world map is available after the village step.
- `PASS` **map_action_works** — adjacent tile status=200; TRAVEL_START status=200 (+10)
  - Player meaning: The player can do a map/travel action after opening the map.
- `PASS` **feedback_report_exists** — last_action_report after map action: summary+next_hint+reason_code+state_delta present (+10)
  - Player meaning: The player receives readable feedback after the map action.
- `PASS` **next_action_after_report_exists** — next_hint=present; export status=200 schema=game_export_response_v1 (+10)
  - Player meaning: The game tells the player what to do after the report/proof step.

## Next interpretation

The automated first-session path is playable enough for closed-alpha hand-off.

