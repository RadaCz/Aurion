# Aurion First Day Guide Gate v1

Verdict: `FIRST_DAY_GUIDE_READY`
Score: `100` / 100

This is a deterministic human-proxy UX heuristic, not a real human fun verdict.

## Steps

- `PASS` **guide_file_exists** — First-day guide JS file exists. (+8)
- `PASS` **guide_loaded_after_scene_polish** — index.html loads the guide after scene polish. (+10)
- `PASS` **five_scene_guide_model** — Guide defines Village/Map/Quests/Reports/More. (+10)
- `PASS` **ui_only_no_network_or_command** — Guide contains no backend calls or command endpoints. (+12)
- `PASS` **action_reward_report_next_loop** — Guide copy contains action/reward/report/proof/replay/next-click loop. (+14)
- `PASS` **human_proxy_disclaimer** — Gate labels the guide as deterministic human-proxy only. (+6)
- `PASS` **scene_switch_uses_existing_owners** — Guide switches through existing scene owners or tabs. (+10)
- `PASS` **started_and_collapsed_state_safe** — Guide only uses browser storage for presentation state. (+8)
- `PASS` **observer_and_bounded_refresh** — Guide re-applies after late DOM rendering. (+8)
- `PASS` **public_api_object_present** — Browser can verify the guide object. (+8)
- `PASS` **player_pain_copy_present** — Guide copy addresses what to click, why it matters, reward and next destination. (+6)

## Friction points

- none
