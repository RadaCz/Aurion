from __future__ import annotations

import json
from pathlib import Path


def test_game_api_error_log_does_not_crash_v1(tmp_path: Path) -> None:
    from clients.game_api.service import _append_game_api_error_jsonl, _game_api_errors_log_path

    workdir = tmp_path / "work"
    workdir.mkdir(parents=True, exist_ok=True)

    rec = {
        "schema": "game_api_error_v1",
        "ok": False,
        "code": "unit_test",
        "message": "boom",
        "details": {"x": 1},
    }

    # Must never raise.
    _append_game_api_error_jsonl(workdir=str(workdir), rec=rec)

    log_path = _game_api_errors_log_path(str(workdir))
    assert log_path.exists()

    lines = log_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    obj = json.loads(lines[0])
    assert obj.get("schema") == "game_api_error_v1"
    assert obj.get("code") == "unit_test"
