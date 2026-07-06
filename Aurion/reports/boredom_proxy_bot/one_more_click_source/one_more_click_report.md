# Aurion One More Click Bot v1

Verdict: `ONE_MORE_CLICK_READY`
One-more-click score: `100` / 100
Ready for human playtest: `True`

## Steps

- `PASS` **progression_base_playable** — progression verdict=PROGRESSION_30MIN_PLAYABLE (+10)
  - Player meaning: The longer scripted player run is still playable before one-more-click scoring.
- `PASS` **first_build_result_visible** — Farm construction started. (+10)
  - Player meaning: After the first build, the player gets a readable outcome instead of silence.
- `PASS` **first_build_next_click_visible** — Open the map and explore a nearby tile while your build queue runs. (+10)
  - Player meaning: After the first build, the player has a next action to click.
- `PASS` **travel_result_visible** — Your party started moving to the selected tile. (+10)
  - Player meaning: After travel/explore, the player gets a readable map result.
- `PASS` **travel_next_click_visible** — Open Reports to review the travel result, then choose the next nearby tile to explore. (+10)
  - Player meaning: After travel/explore, the player has another visible direction.
- `PASS` **second_build_result_visible** — Storage upgrade started. (+10)
  - Player meaning: After the second build/upgrade, the player receives contextual feedback.
- `PASS` **second_build_next_click_visible** — Open the map and explore a nearby tile while your build queue runs. (+10)
  - Player meaning: After the second build/upgrade, the game still points forward.
- `PASS` **ui_next_step_surface_visible** — UI exposes #nextStepPanel or renders last_action_report.next_hint. (+10)
  - Player meaning: The web UI has a surface for showing next-step guidance.
- `PASS` **ui_reward_surface_visible** — UI reward panel and reward helper are wired. (+10)
  - Player meaning: The web UI has a reward surface for making progress feel visible.
- `PASS` **report_proof_path_visible** — Reports/proof/replay words are present in UI surface. (+10)
  - Player meaning: The player can find report/proof evidence after acting.

## Friction points

- none
