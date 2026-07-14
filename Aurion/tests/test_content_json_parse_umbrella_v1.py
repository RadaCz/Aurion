"""Content JSON parseability umbrella guard (2026-07-14 arch guard).

Every JSON file under `game/content/`, `game/config/`, `game/contracts/`,
`game/golden/` must parse as valid JSON. A single stray comma / trailing
comment / mis-quoted key breaks the whole file — the engine surfaces
that as a runtime exception, not a test failure, so a manual edit that
breaks JSON can slip past dev lane if no test exercises the specific
loader.

This one test catches all such regressions in one place. Fast (<1s over
~100 files) and cheap.

The file list is discovered at run-time so a new content JSON is
covered automatically.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

AREAS = ("game/content", "game/config", "game/contracts", "game/golden")


def _all_json() -> list[Path]:
    paths: list[Path] = []
    for area in AREAS:
        d = ROOT / area
        if not d.is_dir():
            continue
        paths.extend(sorted(p for p in d.rglob("*.json") if p.is_file()))
    return paths


def test_every_content_json_parses_v1() -> None:
    bad: list[str] = []
    for p in _all_json():
        try:
            json.loads(p.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            bad.append(f"{p.relative_to(ROOT)}: {str(e)[:100]}")
    assert not bad, (
        "content-JSON files that fail to parse — engine would surface these as "
        "runtime crashes:\n  " + "\n  ".join(bad)
    )


def test_content_json_count_reasonable_v1() -> None:
    """Sanity — regression check against 'a whole content directory got
    accidentally emptied / deleted'."""
    count = len(_all_json())
    assert count >= 50, f"only {count} content-JSON files found — accidental prune?"


def test_top_level_shape_dict_or_list_v1() -> None:
    """Every content JSON should top-level be a dict or a list — never a
    bare string / number / bool. A file that dropped to `null` (empty save)
    would silently satisfy JSONDecoder but crash every downstream consumer."""
    bad: list[str] = []
    for p in _all_json():
        obj = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(obj, (dict, list)):
            bad.append(f"{p.relative_to(ROOT)}: top-level is {type(obj).__name__}")
    assert not bad, (
        "content-JSON files with non-container top-level — downstream loaders will crash:\n  "
        + "\n  ".join(bad)
    )
