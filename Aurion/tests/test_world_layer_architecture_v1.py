"""Architecture: game/world must not depend on game.mvp.tick_runner."""

from __future__ import annotations

import ast
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
WORLD_DIR = REPO / "game" / "world"


def _imports_tick_runner(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    hits: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "game.mvp.tick_runner" or alias.name.startswith("game.mvp.tick_runner."):
                    hits.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module and (node.module == "game.mvp.tick_runner" or node.module.startswith("game.mvp.tick_runner.")):
                hits.append(node.module)
    return hits


def test_game_world_modules_do_not_import_tick_runner() -> None:
    violations: list[str] = []
    for path in sorted(WORLD_DIR.glob("*.py")):
        for mod in _imports_tick_runner(path):
            violations.append(f"{path.relative_to(REPO)} imports {mod}")
    assert violations == []
