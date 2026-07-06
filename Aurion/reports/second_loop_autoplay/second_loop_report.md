# Aurion Second Loop Autoplayer v1

Verdict: `SECOND_LOOP_PLAYABLE`
Score: `100` / 100
Decision score: `100` / 100
Player: `guest_00001`

## Steps

- `PASS` **start_works** — beta/start status=200 player_id=guest_00001 (+10)
  - Player meaning: A brand-new player can start a second-loop proof run.
- `PASS` **village_and_resources_visible** — tile_explain status=200 resources=['clay', 'food', 'iron', 'wood'] suggested=True (+10)
  - Player meaning: The village/economy surface remains visible after bootstrap.
- `PASS` **first_build_feedback** — build status=200; report=summary+next_hint+reason_code+state_delta present (+10)
  - Player meaning: The first build action produces readable player feedback.
- `PASS` **map_travel_feedback** — map=200; adjacent=200; travel=200; report=summary+next_hint+reason_code+state_delta present (+10)
  - Player meaning: The map step produces readable travel/report feedback.
- `PASS` **followup_next_hint_visible** — next_hint present after map/travel report (+10)
  - Player meaning: After the first report, the game still recommends a next action.
- `PASS` **second_build_command_works** — warehouse build status=200 status_text=ok (+10)
  - Player meaning: The player can submit a second village action instead of ending at tutorial step one.
- `PASS` **second_build_feedback_dynamic** — second build report=summary+next_hint+reason_code+state_delta present; summary='Storage upgrade started.' (+10)
  - Player meaning: The second build feedback is contextual and not hardcoded to Farm.
- `PASS` **decision_has_next_action** — next_action=True (+10)
  - Player meaning: The player sees a next action signal after the first loop.
- `PASS` **decision_has_map_option** — map_option=True (+10)
  - Player meaning: The player has a map option/adjacent tile to continue exploring.
- `PASS` **export_proof_exists** — export status=200 schema=game_export_response_v1 (+10)
  - Player meaning: The run can produce proof/evidence for the resulting state.

## Decision flags

- `has_followup_choice`: `True`
- `has_map_option`: `True`
- `has_next_action`: `True`
- `has_reason`: `True`
- `has_report_result`: `True`
- `has_resource_pressure`: `True`
