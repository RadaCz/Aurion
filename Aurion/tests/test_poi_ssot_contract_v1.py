"""D1.3.1: POI SSOT contract — ban production bypass of resolver authority."""

from __future__ import annotations

import ast
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

PRODUCTION_FILES = [
    REPO / "game" / "mvp" / "tick_runner.py",
    REPO / "game" / "mvp" / "status_cli.py",
    REPO / "game" / "mvp" / "ui_map_pois_v1.py",
    REPO / "game" / "mvp" / "dungeon_raid.py",
    REPO / "game" / "mvp" / "map_guidance.py",
    REPO / "clients" / "game_api" / "service.py",
    REPO / "clients" / "game_api" / "village_route.py",
]

FORBIDDEN_IMPORTS = (
    re.compile(r"^\s*from\s+game\.mvp\.map_gen\s+import"),
    re.compile(r"^\s*import\s+game\.mvp\.map_gen"),
    re.compile(r"^\s*from\s+game\.world\.map_generator_buckets\s+import\s+.*\bbase_poi_at\b"),
    re.compile(r"^\s*from\s+game\.world\.map_poi_anchors_v1\s+import\s+.*\btier2_anchors_for_seed\b"),
    re.compile(r"^\s*from\s+game\.world\.map_generator\s+import\s+.*\b_poi_at\b"),
)

FORBIDDEN_CALLS = (
    re.compile(r"\bbase_poi_at\s*\("),
    re.compile(r"\btier2_anchors_for_seed\s*\("),
    re.compile(r"\b_poi_at\s*\("),
)

ALLOWED_RESOLVER_IMPORT = re.compile(r"game\.world\.map_poi_resolver_v1")


def _line_uses_seed_only_get_tile(line: str) -> bool:
    if "get_tile(" not in line:
        return False
    if "poi_context=" in line:
        return False
    if "workdir=" in line:
        return True
    return False


def test_production_files_avoid_poi_ssot_bypass() -> None:
    violations: list[str] = []
    for path in PRODUCTION_FILES:
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        rel = path.relative_to(REPO)
        for i, line in enumerate(text.splitlines(), start=1):
            for pat in FORBIDDEN_IMPORTS:
                if pat.search(line):
                    violations.append(f"{rel}:{i}: forbidden import ({pat.pattern})")
            if ALLOWED_RESOLVER_IMPORT.search(line):
                continue
            for pat in FORBIDDEN_CALLS:
                if pat.search(line):
                    violations.append(f"{rel}:{i}: forbidden call ({pat.pattern})")
            if _line_uses_seed_only_get_tile(line):
                violations.append(f"{rel}:{i}: get_tile(workdir=...) without poi_context")
    assert violations == []
