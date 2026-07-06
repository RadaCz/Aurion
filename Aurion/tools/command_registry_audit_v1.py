"""Audit: every apply_command branch in tick_runner must exist in COMMAND_SET."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Set

from game.mvp.commands import COMMAND_SET


def implemented_command_types(tick_runner_path: Path | None = None) -> Set[str]:
    p = tick_runner_path or Path(__file__).resolve().parents[1] / "game" / "mvp" / "tick_runner.py"
    src = p.read_text(encoding="utf-8")
    return set(re.findall(r'(?:if|elif)\s+ctype\s*==\s*["\']([A-Z0-9_]+)["\']', src))


def missing_from_registry(tick_runner_path: Path | None = None) -> Set[str]:
    impl = implemented_command_types(tick_runner_path)
    return impl - set(COMMAND_SET.keys())


def main() -> int:
    missing = sorted(missing_from_registry())
    if missing:
        print("Commands implemented in tick_runner but missing from COMMAND_SET:")
        for m in missing:
            print(f"  - {m}")
        return 1
    print(f"OK: {len(implemented_command_types())} implemented commands all registered.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
