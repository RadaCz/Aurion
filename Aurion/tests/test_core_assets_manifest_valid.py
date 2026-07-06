from __future__ import annotations

import json
from pathlib import Path


def test_assets_manifest_schema_and_keys() -> None:
    root = Path(__file__).resolve().parents[1]
    p = root / "assets" / "generated" / "manifest.json"
    assert p.exists(), "manifest.json must exist"
    m = json.loads(p.read_text(encoding="utf-8"))
    assert m.get("schema") == "asset_manifest_v1"
    assert int(m.get("version", 0) or 0) >= 1
    for sec in ["buildings", "tiles", "events"]:
        assert sec in m
        assert isinstance(m[sec], dict)
