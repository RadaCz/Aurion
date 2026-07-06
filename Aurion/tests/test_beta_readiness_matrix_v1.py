"""631 — Beta Readiness Matrix: structured status of all product layers."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

pytestmark = [pytest.mark.slow_io]

_GREEN = "GREEN"
_YELLOW = "YELLOW"
_RED = "RED"
_AREAS = {"infra", "game", "studio", "portal", "demo"}


def test_beta_readiness_matrix_overall_green_v1(tmp_path: Path) -> None:
    """All 37 matrix items GREEN — overall status is GREEN."""
    from tools.beta_readiness_matrix_v1 import run_matrix

    doc = run_matrix(report_path=tmp_path / "matrix.json")

    assert (tmp_path / "matrix.json").exists()
    red = [it for it in doc["items"] if it["status"] == _RED]
    yellow = [it for it in doc["items"] if it["status"] == _YELLOW]
    assert doc["overall"] == _GREEN, (
        "Matrix not GREEN.\n"
        + (f"RED: {[it['name'] for it in red]}\n" if red else "")
        + (f"YELLOW: {[it['name'] for it in yellow]}\n" if yellow else "")
    )


def test_beta_readiness_matrix_report_schema_v1(tmp_path: Path) -> None:
    """Report has correct schema, all 5 areas, and total >= 30."""
    from tools.beta_readiness_matrix_v1 import run_matrix

    run_matrix(report_path=tmp_path / "matrix.json")

    raw = json.loads((tmp_path / "matrix.json").read_text(encoding="utf-8"))
    assert raw.get("schema") == "beta_readiness_matrix_v1"
    assert raw.get("total", 0) >= 30, f"expected >= 30 items, got {raw.get('total')}"
    areas = {it["area"] for it in raw.get("items", [])}
    assert _AREAS.issubset(areas), f"missing areas: {_AREAS - areas}"


def test_beta_readiness_matrix_no_red_items_v1(tmp_path: Path) -> None:
    """No RED items in any area."""
    from tools.beta_readiness_matrix_v1 import run_matrix

    doc = run_matrix(report_path=tmp_path / "matrix.json")

    red = [it for it in doc["items"] if it["status"] == _RED]
    assert red == [], f"RED items found: {[it['name'] for it in red]}"


def test_beta_readiness_matrix_infra_all_green_v1(tmp_path: Path) -> None:
    """All infra items are GREEN."""
    from tools.beta_readiness_matrix_v1 import run_matrix

    doc = run_matrix(report_path=tmp_path / "matrix.json")

    infra = [it for it in doc["items"] if it["area"] == "infra"]
    assert infra, "no infra items found"
    not_green = [it for it in infra if it["status"] != _GREEN]
    assert not_green == [], f"infra items not GREEN: {[it['name'] for it in not_green]}"


def test_beta_readiness_matrix_game_endpoints_green_v1(tmp_path: Path) -> None:
    """All game endpoint items are GREEN."""
    from tools.beta_readiness_matrix_v1 import run_matrix

    doc = run_matrix(report_path=tmp_path / "matrix.json")

    endpoint_items = [it for it in doc["items"]
                      if it["area"] == "game" and it["name"].startswith("endpoint_")]
    assert endpoint_items, "no game endpoint items found"
    not_green = [it for it in endpoint_items if it["status"] != _GREEN]
    assert not_green == [], f"game endpoint items not GREEN: {[it['name'] for it in not_green]}"


def test_beta_readiness_matrix_studio_all_green_v1(tmp_path: Path) -> None:
    """All studio items are GREEN."""
    from tools.beta_readiness_matrix_v1 import run_matrix

    doc = run_matrix(report_path=tmp_path / "matrix.json")

    studio = [it for it in doc["items"] if it["area"] == "studio"]
    assert studio, "no studio items found"
    not_green = [it for it in studio if it["status"] != _GREEN]
    assert not_green == [], f"studio items not GREEN: {[it['name'] for it in not_green]}"


def test_beta_readiness_matrix_portal_all_green_v1(tmp_path: Path) -> None:
    """All portal items are GREEN."""
    from tools.beta_readiness_matrix_v1 import run_matrix

    doc = run_matrix(report_path=tmp_path / "matrix.json")

    portal = [it for it in doc["items"] if it["area"] == "portal"]
    assert portal, "no portal items found"
    not_green = [it for it in portal if it["status"] != _GREEN]
    assert not_green == [], f"portal items not GREEN: {[it['name'] for it in not_green]}"


def test_beta_readiness_matrix_demo_all_green_v1(tmp_path: Path) -> None:
    """All demo items are GREEN."""
    from tools.beta_readiness_matrix_v1 import run_matrix

    doc = run_matrix(report_path=tmp_path / "matrix.json")

    demo = [it for it in doc["items"] if it["area"] == "demo"]
    assert demo, "no demo items found"
    not_green = [it for it in demo if it["status"] != _GREEN]
    assert not_green == [], f"demo items not GREEN: {[it['name'] for it in not_green]}"


def test_beta_readiness_matrix_build_matrix_static_v1() -> None:
    """build_matrix() works without filesystem side-effects."""
    from tools.beta_readiness_matrix_v1 import build_matrix

    doc = build_matrix()
    assert doc.get("schema") == "beta_readiness_matrix_v1"
    assert isinstance(doc.get("items"), list)
    assert doc.get("total") == len(doc["items"])
    assert doc.get("overall") in (_GREEN, _YELLOW, _RED)
    assert all(it.get("status") in (_GREEN, _YELLOW, _RED) for it in doc["items"])
    assert all(it.get("area") in _AREAS for it in doc["items"])
