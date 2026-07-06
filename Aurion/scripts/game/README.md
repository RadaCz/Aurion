# Aurion Game scripts (Windows)

These are the canonical game-related scripts. Root-level RUN_GAME_*.cmd are thin wrappers that call these.

## Daily use

- run_game_api.cmd — start Game API (FastAPI)
- run_game_ticker.cmd <workdir> [interval_sec] — ticker service
- run_mini_app.cmd [port] — Telegram mini app dev server
- run_telegram_bot.cmd [workdir] — Telegram bot (requires TELEGRAM_BOT_TOKEN)

## Beta stack helpers

- run_beta_stack.cmd — opens windows for API+ticker+studio+bot+mini app
- reset_beta_work.cmd [workdir] [--keep-logs] [--seed-demo] — reset beta workdir
- health_beta_stack.cmd — health check for beta stack

## Verifiers

- verify_game.cmd — game-only verification pipeline
