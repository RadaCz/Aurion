# Aurion UI First Session Contract v1

Verdict: `UI_FIRST_SESSION_CONTRACT_PASS`
Score: `100` / 100

## Checks

- `PASS` **start_surface_exists** — all required UI markers present (+10)
  - Player meaning: A new player has an obvious entry point and a returning player can continue.
  - File: `clients/game_api/web_ui/index.html`
- `PASS` **main_player_tabs_exist** — all required UI markers present (+10)
  - Player meaning: The UI exposes the five player-facing surfaces: map, village, quests, reports, more.
  - File: `clients/game_api/web_ui/index.html`
- `PASS` **next_step_panel_exists** — all required UI markers present (+10)
  - Player meaning: The UI has a dedicated place for next-step guidance and recent action feedback.
  - File: `clients/game_api/web_ui/index.html`
- `PASS` **village_suggested_action_bound** — all required UI markers present (+10)
  - Player meaning: The village tile can surface a server-provided suggested action and a concrete build CTA.
  - File: `clients/game_api/web_ui/ui/modules/ui_map.js`
- `PASS` **map_tile_action_cta_exists** — all required UI markers present (+10)
  - Player meaning: A map tile has player actions and a path back to reports/proof after activity.
  - File: `clients/game_api/web_ui/ui/modules/ui_map.js`
- `PASS` **disabled_actions_explain_reason** — all required UI markers present (+10)
  - Player meaning: Rejected or blocked actions are explained with player-grade reason text instead of silent failure.
  - File: `clients/game_api/web_ui/ui/modules/ui_errors.js`
- `PASS` **missing_endpoint_buttons_are_disabled_with_reason** — all required UI markers present (+10)
  - Player meaning: Unavailable surfaces are disabled with a visible reason rather than acting broken.
  - File: `clients/game_api/web_ui/ui/modules/ui_boot.js`
- `PASS` **reports_surface_exists** — all required UI markers present (+10)
  - Player meaning: The player can find action evidence, reports, and replay access from the main UI.
  - File: `clients/game_api/web_ui/index.html`
- `PASS` **reports_next_hint_copy_exists** — all required UI markers present (+10)
  - Player meaning: The reports module keeps next-action guidance visible after the player reads feedback.
  - File: `clients/game_api/web_ui/ui/modules/ui_reports.js`
- `PASS` **tab_router_knows_reports** — all required UI markers present (+10)
  - Player meaning: The tab router can move the player between village, map, and reports without custom operator steps.
  - File: `clients/game_api/web_ui/ui/ui_tabs_impl.js`
