# Aurion Open Beta on Telegram (localhost, Windows)

This setup is for **your own testing on your PC**.

## Important: localhost and Telegram

Telegram Mini Apps allow HTTP and IP links in the **test environment**. In production, Telegram requires HTTPS.

So for localhost testing:
- use Telegram Mini Apps test environment
- set the Mini App URL to `http://127.0.0.1:8088/`

## 1) Set env variables (PowerShell)

```powershell
$env:TELEGRAM_BOT_TOKEN="PASTE_YOUR_BOT_TOKEN_HERE"
```

Optional: custom data dir outside repo

```powershell
$env:AURION_DATA_DIR="$env:LOCALAPPDATA\Aurion\open_beta_data"
```

## 2) Run one command

Double click:

- `RUN_OPEN_BETA.cmd`

or from terminal:

```powershell
.\RUN_OPEN_BETA.cmd
```

You should see:
- Game API: `http://127.0.0.1:8098/api/health`
- Mini App UI: `http://127.0.0.1:8088/`

## 3) Open inside Telegram

1. Open your bot in Telegram.
2. Press the button that opens the Mini App.
3. The Mini App will call `POST /api/telegram/bootstrap`.
4. On first open it auto-queues `REGISTER` for `tg_<user_id>`.
5. The ticker applies it within a few seconds and you get your village.

## Quick API checks

```powershell
curl.exe -s http://127.0.0.1:8098/api/health
curl.exe -s http://127.0.0.1:8098/api/game/health
```

## Telemetry

Gameplay activity is appended to:
- `<workdir>\activity_events.jsonl`
- `<workdir>\ops\activity_index.json`
