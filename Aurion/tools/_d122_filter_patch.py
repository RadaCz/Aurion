"""Filter git diff hunks for D1.2.2 index-aware staging (one-shot)."""
from __future__ import annotations

import re
import sys
from pathlib import Path


def _split_hunks(diff: str) -> list[str]:
    parts = re.split(r"(?=^diff --git )", diff, flags=re.M)
    return [p for p in parts if p.strip()]


def _split_file_hunks(file_diff: str) -> list[str]:
    m = re.match(r"^(diff --git.*?\n(?:.*?\n)*?)(?=@@)", file_diff, re.S)
    if not m:
        return [file_diff]
    header = m.group(1)
    rest = file_diff[len(header):]
    bits = re.split(r"(?=^@@ )", rest, flags=re.M)
    return [header] + [b for b in bits if b.strip()]


def filter_tick_runner(diff: str) -> str:
    skip_markers = ("_initial_seen_tiles", "_aff_parts", "_aff_x = int")
    out = []
    for fd in _split_hunks(diff):
        if "tick_runner.py" not in fd:
            continue
        hunks = _split_file_hunks(fd)
        kept = [hunks[0]]
        for h in hunks[1:]:
            if any(m in h for m in skip_markers):
                continue
            kept.append(h)
        out.append("".join(kept))
    return "".join(out)


def filter_service(diff: str) -> str:
    skip_markers = (
        'if path == "/api/game/mafia"',
        "resolve_player_questline",
        "mafia_read_route",
    )
    out = []
    for fd in _split_hunks(diff):
        if "service.py" not in fd:
            continue
        hunks = _split_file_hunks(fd)
        kept = [hunks[0]]
        for h in hunks[1:]:
            if any(m in h for m in skip_markers):
                continue
            if h.count("\n") < 8 and "-                return" in h and "+            return" in h:
                continue
            kept.append(h)
        out.append("".join(kept))
    return "".join(out)


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    full = (root / "game/mvp/tick_runner.py").read_text(encoding="utf-8")
    # read diff from stdin or generate
    import subprocess
    tr_diff = subprocess.check_output(
        ["git", "diff", "game/mvp/tick_runner.py"], cwd=root, text=True)
    sv_diff = subprocess.check_output(
        ["git", "diff", "clients/game_api/service.py"], cwd=root, text=True)
    out = sys.argv[1]
    which = sys.argv[2]
    if which == "tick_runner":
        Path(out).write_text(filter_tick_runner(tr_diff), encoding="utf-8", newline="\n")
    else:
        Path(out).write_text(filter_service(sv_diff), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
