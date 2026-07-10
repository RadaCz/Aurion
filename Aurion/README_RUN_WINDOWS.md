# Aurion — Windows quick run (PowerShell)

_Last updated: 2026-07-10 (v708). The old "V48 living organism" instructions that lived here are obsolete — no API key is needed to run the game._

## Run the game

```powershell
SETUP_FIRST_TIME.cmd     # once, on a fresh machine
AURION.cmd play          # → http://127.0.0.1:8080/play.html
```

Stuck port / 502:

```powershell
AURION.cmd stop
```

## Verify

```powershell
AURION.cmd verify        # dev test lane (~4 min)
AURION.cmd rc            # release candidate gate (~5 min)
```

## More

- Windows troubleshooting: [docs/operations/WINDOWS.md](docs/operations/WINDOWS.md)
- Commands overview: [CMD_OVERVIEW.md](CMD_OVERVIEW.md)
- Current status: [docs/STATUS.md](docs/STATUS.md)
