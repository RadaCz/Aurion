# Windows scripts note (verify_game fix6)

## VERIFY_GAME
Runs:
- creates .venv_game
- installs project editable (-e .)
- installs python-telegram-bot
- runs pytest
- runs one tick (ticker_service --once)

Usage:
  VERIFY_GAME.cmd .\examples\game_workdir

## Normal run
PowerShell:
  $env:TELEGRAM_BOT_TOKEN="xxxxx"
  .\RUN_GAME_STACK.cmd .\examples\game_workdir 10
