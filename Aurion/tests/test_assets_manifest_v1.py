from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "aurion_web" / "assets" / "assets.json"
BUILDINGS = ROOT / "aurion_web" / "assets" / "buildings"


def test_assets_manifest_lists_all_buildings():
    import json

    doc = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert doc["schema"] == "aurion_assets_v1"
    assert len(doc["buildings"]) == 10
    for bid, states in doc["buildings"].items():
        for st in ("empty", "l1", "l3", "l5"):
            rel = states[st]
            assert rel.startswith("assets/buildings/"), rel
            assert (ROOT / "aurion_web" / rel).is_file(), f"missing {rel}"


def test_asset_paths_use_public_prefix():
    import json
    doc = json.loads(MANIFEST.read_text(encoding="utf-8"))
    for states in doc["buildings"].values():
        for rel in states.values():
            assert rel.startswith("assets/buildings/"), rel


def test_building_placeholder_files_exist():
    svgs = list(BUILDINGS.glob("*.svg"))
    assert len(svgs) >= 40
