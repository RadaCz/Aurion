# Aurion UI Runtime Flow Gate v1

Headless browser runtime check for `/game/`. Screenshots are evidence only; verdict is DOM/console based.

Verdict: `UI_RUNTIME_FLOW_READY`
Score: `100` / 100
Screenshots enabled: `True`

## Steps

- `PASS` **browser_prerequisites** — browser and Playwright prerequisites available (+8)
- `PASS` **game_page_loads** — Browser reached /game/ and DOMContentLoaded completed. (+8)
- `PASS` **runtime_scene_globals_present** — StageShell, SceneDirector and ScenePolish globals are present. (+12)
- `PASS` **start_guest_click_works** — Start Guest creates or reuses a visible player/session state. (+8)
- `PASS` **scene_tabs_clickable** — Village/Map/Quests/Reports/More can be activated without click errors. (+12)
- `PASS` **single_scene_contract** — Each scene becomes active and keeps dashboard noise below threshold. (+14)
- `PASS` **village_loop_linked** — Village scene exposes build + map/report continuation. (+8)
- `PASS` **map_loop_linked** — Map scene exposes tile/explore + report continuation. (+8)
- `PASS` **quests_loop_linked** — Quest scene exposes goal/reward/return-to-play guidance. (+6)
- `PASS` **reports_loop_linked** — Reports scene exposes result/proof/next-click guidance. (+6)
- `PASS` **dashboard_noise_below_threshold** — No scene exposes too many major legacy panels at once. (+6)
- `PASS` **no_console_or_page_errors** — No browser console/page/click errors during runtime scene flow. (+4)

## Screenshots

- `reports\ui_runtime_flow\screenshots\00_initial_game.png`
- `reports\ui_runtime_flow\screenshots\01_after_start_guest.png`
- `reports\ui_runtime_flow\screenshots\02_village.png`
- `reports\ui_runtime_flow\screenshots\03_map.png`
- `reports\ui_runtime_flow\screenshots\04_quests.png`
- `reports\ui_runtime_flow\screenshots\05_reports.png`
- `reports\ui_runtime_flow\screenshots\06_more.png`

## Scene DOM summary

- **village**: active=village visible_major=2 visible_top=3 keywords=['build', 'village', 'map', 'report', 'resource']
- **map**: active=map visible_major=1 visible_top=3 keywords=['map', 'tile', 'scout', 'travel', 'report']
- **quests**: active=quests visible_major=6 visible_top=3 keywords=['quest', 'reward', 'goal', 'next', 'village', 'map']
- **reports**: active=reports visible_major=4 visible_top=3 keywords=['report', 'proof', 'replay', 'result', 'next']
- **more**: active=more visible_major=3 visible_top=3 keywords=['hero', 'market', 'alliance', 'advanced', 'more']

## Friction points

- none
