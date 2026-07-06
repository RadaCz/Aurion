from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


def _js_files() -> list[Path]:
    root = Path(__file__).resolve().parents[1]
    dirs = [
        root / "clients" / "game_api" / "web_ui" / "ui",
        root / "clients" / "telegram_mini_app" / "static" / "ui",
    ]
    out: list[Path] = []
    for d in dirs:
        if not d.exists():
            continue
        for p in sorted(d.rglob("*.js"), key=lambda x: str(x.as_posix())):
            if p.is_file():
                out.append(p)
    return out


def test_ui_js_node_check_parses_all_v1() -> None:
    """UI JS syntax must be checkable in default lane.

    Preferred: use Node.js "--check" when available.
    Fallback: deterministic lightweight bracket/string/comment scanner.
    """

    root = Path(__file__).resolve().parents[1]
    files = _js_files()
    assert files, "no ui js files discovered"

    node = shutil.which("node")
    if node is not None:
        for p in files:
            cmd = [node, "--check", str(p)]
            r = subprocess.run(cmd, capture_output=True, text=True)
            assert r.returncode == 0, f"node --check failed for {p}\n{r.stdout}\n{r.stderr}"
        return

    # Fallback: internal deterministic scan.
    from tools.js_syntax_check import check_ui_js_syntax

    issues = check_ui_js_syntax(root)
    assert issues == [], "\n".join([f"{i.path}:{i.line}:{i.col}: {i.message}" for i in issues])
