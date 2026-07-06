from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, Tuple


_FALLBACK_ALLOWED_BUILDINGS = {
    "lumberyard",
    "clay_pit",
    "iron_mine",
    "crop_field",
    "farm",
    "scout_hut",
    # room for future UI slots (non-breaking):
    "hq",
    "barracks",
}

_FALLBACK_ALLOWED_TILES = {"plains", "forest", "hills", "mountains", "swamp", "lake"}

_FALLBACK_ALLOWED_EVENTS = {"spawn", "scout", "expedition", "dungeon"}


def _parse_ids_line(line: str) -> set[str]:
    items = []
    for raw in line.split(","):
        s = raw.strip()
        if not s:
            continue
        items.append(s)
    return set(items)


def _load_allowed_ids(repo_root: Path) -> Tuple[set[str], set[str], set[str]]:
    """Load allowed IDs from docs/ASSET_IDS_LOCK.md.

    If the doc is missing or malformed, fall back to a hardcoded safe set.
    """
    p = repo_root / "docs" / "ASSET_IDS_LOCK.md"
    if not p.exists():
        return _FALLBACK_ALLOWED_BUILDINGS, _FALLBACK_ALLOWED_TILES, _FALLBACK_ALLOWED_EVENTS

    txt = p.read_text(encoding="utf-8").splitlines()
    buildings: set[str] | None = None
    tiles: set[str] | None = None
    events: set[str] | None = None

    def _consume_after(header: str) -> set[str] | None:
        for i, line in enumerate(txt):
            if line.strip().lower() == header.lower():
                # find next non-empty line
                for j in range(i + 1, len(txt)):
                    if txt[j].strip():
                        return _parse_ids_line(txt[j].strip())
        return None

    buildings = _consume_after("## Buildings")
    tiles = _consume_after("## Tiles")
    events = _consume_after("## Events")

    if not buildings or not tiles or not events:
        # fallback if doc format drifted
        return _FALLBACK_ALLOWED_BUILDINGS, _FALLBACK_ALLOWED_TILES, _FALLBACK_ALLOWED_EVENTS
    return buildings, tiles, events


def _fail(msg: str) -> int:
    print(f"FAIL: {msg}")
    return 2


def _load_json(p: Path) -> Dict[str, Any]:
    return json.loads(p.read_text(encoding="utf-8"))


def _validate_rel_path(rel: str) -> None:
    if not isinstance(rel, str) or not rel:
        raise ValueError("file path must be non-empty string")
    if rel.startswith("/") or rel.startswith("\\"):
        raise ValueError("file path must be relative")
    # normalize separators
    norm = rel.replace("\\", "/")
    parts = [p for p in norm.split("/") if p]
    if any(p == ".." for p in parts):
        raise ValueError("file path must not contain '..'")


def validate_manifest(manifest: Dict[str, Any], *, repo_root: Path) -> None:
    if manifest.get("schema") != "asset_manifest_v1":
        raise ValueError("invalid schema")
    if int(manifest.get("version", 0) or 0) <= 0:
        raise ValueError("invalid version")

    allowed_buildings, allowed_tiles, allowed_events = _load_allowed_ids(repo_root)
    sections = {
        "buildings": (allowed_buildings, "buildings/"),
        "tiles": (allowed_tiles, "tiles/"),
        "events": (allowed_events, "events/"),
    }
    base_dir = repo_root / "assets" / "generated"

    for sec, (allowed, prefix) in sections.items():
        data = manifest.get(sec)
        if data is None:
            continue
        if not isinstance(data, dict):
            raise ValueError(f"{sec} must be a dict")
        for key, entry in data.items():
            if key not in allowed:
                raise ValueError(f"unknown {sec} key: {key}")
            if not isinstance(entry, dict) or "file" not in entry:
                raise ValueError(f"{sec}.{key} must be object with 'file'")
            rel = str(entry.get("file") or "")
            _validate_rel_path(rel)
            rel_norm = rel.replace("\\", "/")
            if not rel_norm.startswith(prefix):
                raise ValueError(f"{sec}.{key}.file must start with '{prefix}'")

            # Existence is advisory (SD outputs may be added gradually)
            fpath = base_dir / rel_norm
            if not fpath.exists():
                print(f"WARN: missing file for {sec}.{key}: {rel_norm}")


def main(argv: list[str] | None = None) -> int:
    argv = argv or sys.argv[1:]
    repo_root = Path(__file__).resolve().parents[1]
    manifest_path = repo_root / "assets" / "generated" / "manifest.json"
    if not manifest_path.exists():
        return _fail("assets/generated/manifest.json not found")
    try:
        manifest = _load_json(manifest_path)
        validate_manifest(manifest, repo_root=repo_root)
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        return _fail(str(e))
    print("OK: assets manifest valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
