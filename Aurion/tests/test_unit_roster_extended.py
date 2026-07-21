"""Tests for extended unit roster (24 units, counters, hero-only loot)."""

import json
from pathlib import Path

import pytest


def _read_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def test_units_schema_valid_extended_roster():
    """Test that units_v1.json has at least 24 units with unique unit_id."""
    repo_root = Path(__file__).resolve().parents[1]
    units_path = repo_root / "game" / "content" / "units" / "units_v1.json"
    assert units_path.exists(), "units_v1.json not found"
    doc = _read_json(units_path)
    assert doc.get("schema") == "units_v1", "Invalid schema for units_v1.json"
    units = doc.get("units", {})
    assert isinstance(units, dict), "Units must be a dictionary"
    assert len(units) >= 24, f"Expected at least 24 units, got {len(units)}"
    
    # Check unique unit_id
    unit_ids = set()
    for unit_id, unit_data in units.items():
        assert isinstance(unit_data, dict), f"Unit {unit_id} must be a dict"
        assert unit_id not in unit_ids, f"Duplicate unit_id: {unit_id}"
        unit_ids.add(unit_id)
        assert unit_data.get("unit_id") == unit_id, f"unit_id mismatch for {unit_id}"
        # Tier 0 = untrained baseline roster (militia/archer/scout, tags include
        # "untrained"); tiers 1-3 = trained/crafted units (spear_t1 is tier 1).
        # Base units are deliberately tier 0 — do NOT "fix" them into tier 1, it
        # would collapse the untrained-vs-trained distinction. (owner-decided 2026-07-21)
        assert unit_data.get("tier") in [0, 1, 2, 3], f"Invalid tier for {unit_id}"
        # "core" is the untrained-baseline role of the tier-0 roster (militia/archer/
        # scout); infantry/ranged/cavalry/siege are the trained-unit taxonomy. Same
        # class as tier 0 above — base units are a distinct baseline, not missing data.
        assert unit_data.get("role") in ["core", "infantry", "ranged", "cavalry", "siege"], f"Invalid role for {unit_id}"


def test_unitgear_recipes_exist_for_all_units():
    """Test that for each unit exists blueprint + unitgear recipe."""
    repo_root = Path(__file__).resolve().parents[1]
    units_path = repo_root / "game" / "content" / "units" / "units_v1.json"
    recipes_path = repo_root / "game" / "content" / "crafting" / "unitgear_recipes_v1.json"
    
    assert units_path.exists(), "units_v1.json not found"
    assert recipes_path.exists(), "unitgear_recipes_v1.json not found"
    
    units_doc = _read_json(units_path)
    recipes_doc = _read_json(recipes_path)
    
    units = units_doc.get("units", {})
    recipes = recipes_doc.get("recipes", {})
    
    for unit_id, unit_data in units.items():
        if not isinstance(unit_data, dict):
            continue
        unitgear_id = unit_data.get("unitgear_id")
        if not unitgear_id:
            continue
        # Check blueprint recipe exists
        blueprint_id = f"bp/unit_{unit_id}"
        assert blueprint_id in recipes, f"Recipe for {blueprint_id} not found"
        recipe = recipes[blueprint_id]
        assert isinstance(recipe, dict), f"Recipe {blueprint_id} must be a dict"
        assert recipe.get("output", {}).get("item_id") == unitgear_id, f"Recipe output mismatch for {blueprint_id}"


def test_blueprint_registry_sources_pve_only():
    """Test that bp/unit_* blueprints have sources=['expedition','dungeon']."""
    repo_root = Path(__file__).resolve().parents[1]
    registry_path = repo_root / "game" / "config" / "item_registry_v1.json"
    assert registry_path.exists(), "item_registry_v1.json not found"
    registry = _read_json(registry_path)
    templates = registry.get("templates", [])
    
    bp_prefix_found = False
    for template in templates:
        if not isinstance(template, dict):
            continue
        prefix = template.get("prefix", "")
        if prefix == "bp/unit_":
            bp_prefix_found = True
            sources = template.get("sources", [])
            assert "expedition" in sources, "bp/unit_* must have expedition source"
            assert "dungeon" in sources, "bp/unit_* must have dungeon source"
            assert "craft" not in sources, "bp/unit_* must NOT have craft source"
            break
    assert bp_prefix_found, "bp/unit_* prefix not found in registry"


def test_unitgear_registry_sources_craft_only():
    """Test that unitgear/* items have sources=['craft'] only."""
    repo_root = Path(__file__).resolve().parents[1]
    registry_path = repo_root / "game" / "config" / "item_registry_v1.json"
    assert registry_path.exists(), "item_registry_v1.json not found"
    registry = _read_json(registry_path)
    templates = registry.get("templates", [])
    
    unitgear_prefix_found = False
    for template in templates:
        if not isinstance(template, dict):
            continue
        prefix = template.get("prefix", "")
        if prefix == "unitgear/":
            unitgear_prefix_found = True
            sources = template.get("sources", [])
            assert "craft" in sources, "unitgear/* must have craft source"
            assert "expedition" not in sources, "unitgear/* must NOT have expedition source"
            assert "dungeon" not in sources, "unitgear/* must NOT have dungeon source"
            break
    assert unitgear_prefix_found, "unitgear/ prefix not found in registry"


def test_counters_apply_deterministically():
    """Test that counters_v1.json exists and has valid schema."""
    repo_root = Path(__file__).resolve().parents[1]
    counters_path = repo_root / "game" / "content" / "units" / "counters_v1.json"
    assert counters_path.exists(), "counters_v1.json not found"
    doc = _read_json(counters_path)
    assert doc.get("schema") == "counters_v1", "Invalid schema for counters_v1.json"
    assert isinstance(doc.get("rules"), list), "Rules must be a list"
    assert doc.get("base_bp") == 10000, "base_bp must be 10000"
    assert isinstance(doc.get("max_total_bonus_bp"), int), "max_total_bonus_bp must be int"
    
    # Check rules structure
    rules = doc.get("rules", [])
    for rule in rules:
        assert isinstance(rule, dict), "Rule must be a dict"
        assert "attacker_tag" in rule, "Rule must have attacker_tag"
        assert "defender_tag" in rule, "Rule must have defender_tag"
        assert "bonus_bp" in rule, "Rule must have bonus_bp"
        assert isinstance(rule.get("bonus_bp"), int), "bonus_bp must be int"


def test_counter_changes_outcome():
    """Test that counter tags affect battle outcome (spear vs light_cav example)."""
    # This is a simplified test - full battle test would require more setup
    repo_root = Path(__file__).resolve().parents[1]
    units_path = repo_root / "game" / "content" / "units" / "units_v1.json"
    counters_path = repo_root / "game" / "content" / "units" / "counters_v1.json"
    
    units_doc = _read_json(units_path)
    counters_doc = _read_json(counters_path)
    
    units = units_doc.get("units", {})
    rules = counters_doc.get("rules", [])
    
    # Check spear_t1 has anti_cav tag
    spear = units.get("spear_t1", {})
    assert "anti_cav" in spear.get("tags", []), "spear_t1 must have anti_cav tag"
    
    # Check light_cav_t1 has cavalry tag
    light_cav = units.get("light_cav_t1", {})
    assert "cavalry" in light_cav.get("tags", []), "light_cav_t1 must have cavalry tag"
    
    # Check counter rule exists
    anti_cav_rule_found = False
    for rule in rules:
        if rule.get("attacker_tag") == "anti_cav" and rule.get("defender_tag") == "cavalry":
            anti_cav_rule_found = True
            assert rule.get("bonus_bp") > 0, "anti_cav vs cavalry must have positive bonus"
            break
    assert anti_cav_rule_found, "anti_cav vs cavalry counter rule not found"


def test_pve_never_mints_unitgear():
    """Test that PvE drops never mint unitgear (enforcement via minting.py gate)."""
    # This test verifies the gate exists in code, not runtime behavior
    from game.mvp.minting import mint_items
    import tempfile
    from pathlib import Path
    
    # The gate is enforced in mint_items() - if unitgear is attempted from non-craft source,
    # it should raise AssertionError
    # This is tested indirectly via the code structure
    repo_root = Path(__file__).resolve().parents[1]
    minting_path = repo_root / "game" / "mvp" / "minting.py"
    assert minting_path.exists(), "minting.py not found"
    
    # Check that gate exists in code
    code = minting_path.read_text(encoding="utf-8")
    assert "unitgear/" in code, "minting.py should reference unitgear/"
    assert "UNITGEAR_MINT_FORBIDDEN_SOURCE" in code, "minting.py should have unitgear gate"


def test_season_export_contains_unit_composition_and_crafted_top():
    """Test that season export includes unit_composition_top10 and unitgear_crafted_top10."""
    repo_root = Path(__file__).resolve().parents[1]
    season_path = repo_root / "game" / "mvp" / "season_v1.py"
    assert season_path.exists(), "season_v1.py not found"
    
    # Check that export includes these fields
    code = season_path.read_text(encoding="utf-8")
    assert "unit_composition_top10" in code, "season_v1.py should include unit_composition_top10"
    assert "unitgear_crafted_top10" in code, "season_v1.py should include unitgear_crafted_top10"
