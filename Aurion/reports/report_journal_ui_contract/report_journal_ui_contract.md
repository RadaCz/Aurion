# Aurion Report Journal UI Contract v1

Verdict: `REPORT_JOURNAL_UI_CONTRACT_PASS`
Score: `100` / 100

## Player route

Action → report journal → replay/proof → outcome summary → next choice.

## Checks

- `PASS` **reports_tab_is_primary_navigation** — all required report journal UI markers present (+10)
  - Player meaning: Reports are reachable from the primary player navigation, not hidden in developer tools.
  - File: `clients/game_api/web_ui/index.html`
- `PASS` **report_journal_surface_exists** — all required report journal UI markers present (+10)
  - Player meaning: The player has a report journal surface with a list, readable output, and replay entry point.
  - File: `clients/game_api/web_ui/index.html`
- `PASS` **latest_action_feedback_has_home** — all required report journal UI markers present (+10)
  - Player meaning: The latest action, proof export, and next-step guidance have visible UI homes.
  - File: `clients/game_api/web_ui/index.html`
- `PASS` **proof_strip_summarizes_recent_evidence** — all required report journal UI markers present (+10)
  - Player meaning: A player can find the last high-value proof without hunting through raw JSON.
  - File: `clients/game_api/web_ui/index.html`
- `PASS` **proof_strip_keeps_next_choice_visible** — all required report journal UI markers present (+10)
  - Player meaning: After reading a proof/report, the UI keeps the next recommended choice visible.
  - File: `clients/game_api/web_ui/index.html`
- `PASS` **proof_strip_keeps_outcome_visible** — all required report journal UI markers present (+10)
  - Player meaning: The report surface summarizes outcome/reward signals instead of forcing the player to parse raw payloads.
  - File: `clients/game_api/web_ui/index.html`
- `PASS` **replay_panel_is_replay_first** — all required report journal UI markers present (+10)
  - Player meaning: Replay is a first-class report-reading surface with controls, hash/proof badge, and readable outcome overlay.
  - File: `clients/game_api/web_ui/index.html`
- `PASS` **reports_module_opens_replay_first** — all required report journal UI markers present (+10)
  - Player meaning: Opening a report prefers the replay path when replay evidence exists.
  - File: `clients/game_api/web_ui/ui/modules/ui_reports.js`
- `PASS` **map_actions_link_back_to_report_proof** — all required report journal UI markers present (+10)
  - Player meaning: Map activity has a visible path back to report/proof evidence.
  - File: `clients/game_api/web_ui/ui/modules/ui_map.js`
- `PASS` **telegram_reports_surface_keeps_parity** — all required report journal UI markers present (+10)
  - Player meaning: Telegram Mini App keeps the same basic report/replay/proof surfaces as the web client.
  - File: `clients/telegram_mini_app/static/index.html`
