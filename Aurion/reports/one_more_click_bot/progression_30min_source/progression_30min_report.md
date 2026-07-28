# Aurion 30-minute Progression Autoplayer v1

Verdict: `PROGRESSION_30MIN_PLAYABLE`
Progression score: `100` / 100
Economy score: `100` / 100
Decision score: `100` / 100
Copy score: `100` / 100
Proof score: `100` / 100

## Steps

- `PASS` **start_works** — beta/start status=200 player_id=guest_00001 (+10)
  - Player meaning: A brand-new player can start the long-session proof.
- `PASS` **village_resources_visible** — tile_explain status=200 resources={'wood': 155, 'clay': 244, 'iron': 324, 'food': 131} (+10)
  - Player meaning: The player sees the village economy before making decisions.
- `PASS` **first_build_feedback** — build status=200; report=summary+next_hint+reason_code+state_delta present (+10)
  - Player meaning: The first build produces readable player feedback.
- `PASS` **tick_progression_advances** — tick 2->10 (+10)
  - Player meaning: The world advances through ticks without real-time waiting.
- `PASS` **build_completion_evidence** — BUILD_START=True BUILD_FINISHED/building_level=True (+10)
  - Player meaning: The first build has progress/completion evidence after ticks advance.
- `PASS` **map_travel_report** — map=200; adjacent=200; travel=200; report=summary+next_hint+reason_code+state_delta present; travel_event=True (+10)
  - Player meaning: The player can move/explore on the map and receive a report.
- `PASS` **second_build_feedback_dynamic** — second build=200; report=summary+next_hint+reason_code+state_delta present; summary='Storage upgrade started.' (+10)
  - Player meaning: A second build/upgrade uses contextual copy, not the first-script text.
- `PASS` **economy_pressure_evidence** — resources + resource delta + build progress/completion + second build accepted (+10)
  - Player meaning: Resources, costs/progress, and deltas create an economic reason to choose next actions.
- `PASS` **followup_choice_exists** — next hints after travel and second build are present (+10)
  - Player meaning: After the second loop, the game still gives the player a next choice.
- `PASS` **export_proof_exists** — export status=200 schema=game_export_response_v1 (+10)
  - Player meaning: The session can be exported as proof/evidence.

## Score flags

### economy_flags
- `build_completion_seen`: PASS
- `build_start_seen`: PASS
- `resource_delta_after_ticks`: PASS
- `resource_state_exists`: PASS
- `second_build_accepted`: PASS

### decision_flags
- `map_option_exists`: PASS
- `next_hint_after_first_build`: PASS
- `next_hint_after_second_build`: PASS
- `next_hint_after_travel`: PASS

### copy_flags
- `first_build_copy_player_facing`: PASS
- `raw_command_tokens_absent`: PASS
- `second_build_copy_contextual`: PASS
- `travel_copy_player_facing`: PASS

### proof_flags
- `event_log_present`: PASS
- `export_schema_present`: PASS

