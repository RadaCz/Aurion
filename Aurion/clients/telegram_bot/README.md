# Telegram Bot Wrapper (MVP)

Goal: Telegram bot is **only a client wrapper**.
- Bot translates messages -> engine commands (via `game/client_writer.py`)
- Engine does **not** know Telegram exists
- Bot does **not** tick the world (ticker is separate)

## Identity (ONE TRUTH)
`player_id = "tg_<telegram_user_id>"`

## Idempotence (ONE TRUTH)
`client_request_id = "tgmsg_<chat_id>_<message_id>"`

## Run (optional dependency)
This wrapper supports `python-telegram-bot` (recommended). It's imported **only at runtime**.

### Install
```powershell
python -m pip install python-telegram-bot==21.6
```

### Start bot
```powershell
$env:TELEGRAM_BOT_TOKEN="YOUR_TOKEN"
python -m clients.telegram_bot.bot --workdir .\game_workdir
```

### Commands
- `/start` -> ensure player exists, optionally FOUND_VILLAGE
- `/status` -> read-only status summary
- `/build <building> [level]`
- `/train <unit> <count>`
- `/send <from_village> <to_village> militia=<count>`
- `/report [id]` -> list or show

The bot uses `game/client_writer.py` so it writes deterministic JSON commands.
