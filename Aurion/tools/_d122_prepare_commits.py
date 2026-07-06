"""Prepare D1.2.2-only file versions for index-aware commits (one-shot)."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _head(path: str) -> str:
    return subprocess.check_output(
        ["git", "show", f"HEAD:{path}"], cwd=ROOT, text=True, encoding="utf-8", errors="replace"
    )


def tick_runner_d122_only() -> str:
    tr = (ROOT / "game/mvp/tick_runner.py").read_text(encoding="utf-8")
    head = _head("game/mvp/tick_runner.py")
    head_fog = re.search(
        r"def _initial_seen_tiles\(.*?\n(?:.*?\n)*?    return out\n", head, re.S
    ).group(0)
    tr = re.sub(
        r"def _initial_seen_tiles\(.*?\n(?:.*?\n)*?    return initial_seen_tiles\(cx, cy, radius\)\n",
        head_fog,
        tr,
        count=1,
    )
    new_aff = (
        "                if not (_aff_parts[0].lstrip(\"-\").isdigit() and "
        "_aff_parts[1].lstrip(\"-\").isdigit()):\n"
        "                    continue\n"
        "                _aff_x = int(_aff_parts[0])\n"
        "                _aff_y = int(_aff_parts[1])"
    )
    old_aff = (
        "                try:\n"
        "                    _aff_x = int(_aff_parts[0])\n"
        "                    _aff_y = int(_aff_parts[1])\n"
        "                except (ValueError, TypeError):\n"
        "                    continue"
    )
    if new_aff in tr:
        tr = tr.replace(new_aff, old_aff)
    return tr


def service_d122_only() -> str:
    sv = (ROOT / "clients/game_api/service.py").read_text(encoding="utf-8")
    head = _head("clients/game_api/service.py")
    # Restore mafia block from HEAD
    mafia_head = re.search(
        r'        if path == "/api/game/mafia":.*?\n            return\n\n        if path == "/api/game/squads":',
        head,
        re.S,
    ).group(0)
    mafia_cur = re.search(
        r'        if path == "/api/game/mafia":.*?\n            return\n\n        if path == "/api/game/squads":',
        sv,
        re.S,
    ).group(0)
    sv = sv.replace(mafia_cur, mafia_head)
    # Restore questline hunk
    sv = sv.replace(
        "from game.mvp.quests_v1 import compute_player_quests, resolve_player_questline\n"
        '                questline = resolve_player_questline(self._get_workdir()) if quest_id.startswith("t2_") else None',
        'from game.mvp.quests_v1 import compute_player_quests\n'
        '                questline = "tutorial_v2" if quest_id.startswith("t2_") else None',
    )
    # Restore navigator return indent (owner)
    sv = sv.replace(
        "                print(\"[OPS_WARN] game_api service swallowed exception\", str(e))\n"
        "            return\n\n        if path == \"/api/game/dungeons/recent\":",
        "                print(\"[OPS_WARN] game_api service swallowed exception\", str(e))\n"
        "                return\n\n        if path == \"/api/game/dungeons/recent\":",
    )
    return sv


def main() -> None:
    which = sys.argv[1]
    if which == "tick_runner":
        out = tick_runner_d122_only()
        (ROOT / "game/mvp/tick_runner.py").write_text(out, encoding="utf-8", newline="\n")
    elif which == "service":
        out = service_d122_only()
        (ROOT / "clients/game_api/service.py").write_text(out, encoding="utf-8", newline="\n")
    elif which == "save_full":
        (ROOT / ".d122_full_tick_runner.py.bak").write_text(
            (ROOT / "game/mvp/tick_runner.py").read_text(encoding="utf-8"), encoding="utf-8", newline="\n"
        )
        (ROOT / ".d122_full_service.py.bak").write_text(
            (ROOT / "clients/game_api/service.py").read_text(encoding="utf-8"), encoding="utf-8", newline="\n"
        )
    elif which == "restore_full":
        (ROOT / "game/mvp/tick_runner.py").write_text(
            (ROOT / ".d122_full_tick_runner.py.bak").read_text(encoding="utf-8"), encoding="utf-8", newline="\n"
        )
        (ROOT / "clients/game_api/service.py").write_text(
            (ROOT / ".d122_full_service.py.bak").read_text(encoding="utf-8"), encoding="utf-8", newline="\n"
        )
    else:
        raise SystemExit(f"unknown: {which}")


if __name__ == "__main__":
    main()
