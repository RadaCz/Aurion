# Aurion UI Runtime Console P1 Repair Gate v1

Verdict: `UI_RUNTIME_CONSOLE_P1_REPAIR_READY`
Score: `100` / 100

## Steps

- `PASS` **market_list_offers_handler_exists** — /api/game/market/list_offers handler is present (market_api_route + service dispatch). (+12)
- `PASS` **market_list_offers_returns_after_success** — list_offers 200 response returns immediately and cannot fall through to a later 404. (+26)
- `PASS` **runtime_gate_exports_errors** — Runtime flow report includes console/page/click error arrays. (+20)
- `PASS` **runtime_gate_prints_errors** — RUN_UI_RUNTIME_FLOW_GATE output includes runtime_errors for immediate triage. (+14)
- `PASS` **unsafe_known_console_writes_guarded_web** — Known dungeonOut missing-DOM writes remain guarded in web UI. (+12)
- `PASS` **unsafe_known_console_writes_guarded_telegram** — Known dungeonOut missing-DOM writes remain guarded in Telegram UI. (+8)
- `PASS` **no_core_or_truth_imports** — Repair gate does not import Game/Core truth runtime layers. (+8)

## Friction points

- none
