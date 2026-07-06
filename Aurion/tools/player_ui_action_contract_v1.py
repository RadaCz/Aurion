"""Aurion Player UI Action Contract v1.

Purpose
-------
Verify that the web UI and Telegram MiniApp expose every action a player
needs to complete the core game loop. Each action must have:
  - a UI signal (string reference in HTML/JS source)
  - an endpoint or command reference that ties it to the backend

This is a static analysis proof — no browser, no server.

Report schema: player_ui_action_contract_v1

Exit codes:
  0 — all required actions found
  1 — one or more required actions missing
  2 — exception during scan
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

# Scan roots: web UI + Telegram MiniApp.
_UI_ROOTS: list[Path] = [
    ROOT / "clients" / "game_api" / "web_ui",
    ROOT / "clients" / "telegram_mini_app" / "static",
]

# Each action: (name, ui_signal, endpoint_or_command)
# ui_signal: string that must appear in at least one UI source file.
# endpoint_or_command: backend path or command type that must also appear in sources.
REQUIRED_ACTIONS: list[dict[str, str]] = [
    {
        "name": "start_bootstrap",
        "ui_signal": "beta/start",
        "endpoint_or_command": "/api/game/beta/start",
    },
    {
        "name": "open_profile",
        "ui_signal": "/api/game/profile",
        "endpoint_or_command": "/api/game/profile",
    },
    {
        "name": "open_map",
        "ui_signal": "/api/game/map",
        "endpoint_or_command": "/api/game/map",
    },
    {
        "name": "select_tile",
        "ui_signal": "tile_explain",
        "endpoint_or_command": "/api/game/map/tile_explain",
    },
    {
        "name": "travel_start",
        "ui_signal": "TRAVEL_START",
        "endpoint_or_command": "TRAVEL_START",
    },
    {
        "name": "dungeon_enter",
        "ui_signal": "DUNGEON_ENTER",
        "endpoint_or_command": "DUNGEON_ENTER",
    },
    {
        "name": "open_village",
        "ui_signal": "village_panel",
        "endpoint_or_command": "village_panel",
    },
    {
        "name": "start_building_upgrade",
        "ui_signal": "VILLAGE_UPGRADE",
        "endpoint_or_command": "VILLAGE_UPGRADE",
    },
    {
        "name": "open_reports",
        "ui_signal": "/api/game/reports",
        "endpoint_or_command": "/api/game/reports",
    },
    {
        "name": "submit_command",
        "ui_signal": "/api/game/command",
        "endpoint_or_command": "/api/game/command",
    },
]


def _build_corpus(ui_roots: list[Path]) -> str:
    """Concatenate all JS + HTML source text from the UI roots."""
    parts: list[str] = []
    for root in ui_roots:
        if not root.exists():
            continue
        for f in sorted(root.rglob("*")):
            if f.suffix not in {".html", ".js", ".ts"}:
                continue
            try:
                parts.append(f.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                pass
    return "\n".join(parts)


def run_proof(report_path: Path) -> dict[str, Any]:
    corpus = _build_corpus(_UI_ROOTS)

    action_records: list[dict[str, Any]] = []
    missing: list[str] = []

    for action in REQUIRED_ACTIONS:
        ui_found = action["ui_signal"] in corpus
        handler_found = action["endpoint_or_command"] in corpus
        overall = ui_found and handler_found
        if not overall:
            missing.append(action["name"])
        action_records.append({
            "name": action["name"],
            "ui_found": ui_found,
            "handler_found": handler_found,
            "endpoint_or_command": action["endpoint_or_command"],
        })

    doc: dict[str, Any] = {
        "schema": "player_ui_action_contract_v1",
        "ok": len(missing) == 0,
        "required_count": len(REQUIRED_ACTIONS),
        "found_count": len(REQUIRED_ACTIONS) - len(missing),
        "missing": sorted(missing),
        "actions": action_records,
    }

    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Aurion Player UI Action Contract v1")
    parser.add_argument("--report", default=str(ROOT / "reports" / "player_ui_action_contract_v1.json"))
    args = parser.parse_args(argv)
    try:
        report_path = guard_repo_write(Path(str(args.report)).resolve())
        doc = run_proof(report_path)
        print(f"[UI_ACTION] ok={doc['ok']}  found={doc['found_count']}/{doc['required_count']}")
        if doc["missing"]:
            print(f"[UI_ACTION] MISSING: {doc['missing']}")
            return 1
        return 0
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        print(f"[UI_ACTION] ERROR: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
