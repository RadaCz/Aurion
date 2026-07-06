from __future__ import annotations

from pathlib import Path


def test_windows_cmd_inventory_is_present() -> None:
    root = Path(__file__).resolve().parents[1]
    cmd_dir = root / "scripts" / "windows"
    assert cmd_dir.exists(), "scripts/windows missing"

    expected = {
        "RUN_BETA_STACK.cmd",
        "RUN_GAME_API.cmd",
        "RUN_GAME_API_DEV.cmd",
        "RUN_GAME_STACK.cmd",
        "RUN_GAME_TICKER.cmd",
        "RUN_GAME_TICKER_MULTI.cmd",
        "RUN_MINI_APP.cmd",
        "RUN_STUDIO.cmd",
        "RUN_TELEGRAM_BOT.cmd",
        "RUN_WEB.cmd",
        "RUN_WEB_STACK.cmd",
        "RUN_WEB_STACK_LAN.cmd",
        "SETUP_AND_RUN_WEB.cmd",
        "RUN_PLAY.cmd",
        "RUN_OPEN_BETA.cmd",
        "SMOKE_ALL.cmd",
        "SMOKE_WEB.cmd",
        "SMOKE_VS1.cmd",
        "RESET_WORLD.cmd",
        "RESET_BETA_WORK.cmd",
    }

    present = {p.name for p in cmd_dir.glob("*.cmd")}
    missing = sorted(expected - present)
    assert missing == [], f"missing windows scripts: {missing}"
