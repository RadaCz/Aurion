"""632 — Product Demo Runner v2: full 5-step demo with human-readable report."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

pytestmark = [pytest.mark.slow_io]

_EXPECTED_STEPS = {
    "beta_readiness_matrix",
    "game_journey",
    "studio_journey",
    "portal_checks",
    "export_proof_check",
}


def test_product_demo_runner_v2_passes(tmp_path: Path) -> None:
    """All 5 steps pass and verdict is AURION_PRODUCT_DEMO_PASS."""
    from tools.product_demo_runner_v2 import run_demo

    doc = run_demo(
        workdir=tmp_path / "wd",
        json_path=tmp_path / "demo.json",
        md_path=tmp_path / "demo.md",
    )

    assert (tmp_path / "demo.json").exists()
    assert (tmp_path / "demo.md").exists()
    assert doc.get("verdict") == "AURION_PRODUCT_DEMO_PASS", (
        f"Demo did not pass. failed_checks={doc.get('failed_checks')}\n"
        + "\n".join(
            f"  {'OK' if s['ok'] else 'FAIL'} {s['name']}: {s['detail']}"
            for s in doc.get("steps", [])
        )
    )
    assert doc.get("ok") is True
    assert doc.get("failed_checks") == []


def test_product_demo_runner_v2_report_schema(tmp_path: Path) -> None:
    """Report has schema, verdict, date, and all 5 steps."""
    from tools.product_demo_runner_v2 import run_demo

    run_demo(workdir=tmp_path / "wd", json_path=tmp_path / "demo.json", md_path=tmp_path / "demo.md")

    raw = json.loads((tmp_path / "demo.json").read_text(encoding="utf-8"))
    assert raw.get("schema") == "product_demo_runner_v2"
    assert raw.get("verdict") in ("AURION_PRODUCT_DEMO_PASS", "AURION_PRODUCT_DEMO_FAIL")
    assert raw.get("date"), "date field missing"

    step_names = {s["name"] for s in raw.get("steps", [])}
    missing = _EXPECTED_STEPS - step_names
    assert not missing, f"missing steps: {missing}"


def test_product_demo_runner_v2_md_report_exists(tmp_path: Path) -> None:
    """Markdown report is written and contains verdict."""
    from tools.product_demo_runner_v2 import run_demo

    run_demo(workdir=tmp_path / "wd", json_path=tmp_path / "demo.json", md_path=tmp_path / "demo.md")

    md = (tmp_path / "demo.md").read_text(encoding="utf-8")
    assert "AURION_PRODUCT_DEMO" in md, "verdict missing from markdown report"
    assert "Beta Readiness Matrix" in md, "matrix section missing from markdown"


def test_product_demo_runner_v2_beta_matrix_green(tmp_path: Path) -> None:
    """Beta Readiness Matrix step reports GREEN."""
    from tools.product_demo_runner_v2 import run_demo

    doc = run_demo(workdir=tmp_path / "wd", json_path=tmp_path / "demo.json", md_path=tmp_path / "demo.md")

    bm = doc.get("beta_matrix", {})
    assert bm.get("ok") is True, f"beta_matrix not ok: {bm}"
    assert bm.get("overall") == "GREEN", f"beta_matrix overall not GREEN: {bm.get('overall')}"


def test_product_demo_runner_v2_game_step_pass(tmp_path: Path) -> None:
    """Game journey step reports ok=True."""
    from tools.product_demo_runner_v2 import run_demo

    doc = run_demo(workdir=tmp_path / "wd", json_path=tmp_path / "demo.json", md_path=tmp_path / "demo.md")

    game_step = next((s for s in doc["steps"] if s["name"] == "game_journey"), None)
    assert game_step is not None, "game_journey step missing"
    assert game_step["ok"] is True, f"game_journey failed: {game_step}"


def test_product_demo_runner_v2_studio_step_pass(tmp_path: Path) -> None:
    """Studio journey step reports ok=True."""
    from tools.product_demo_runner_v2 import run_demo

    doc = run_demo(workdir=tmp_path / "wd", json_path=tmp_path / "demo.json", md_path=tmp_path / "demo.md")

    studio_step = next((s for s in doc["steps"] if s["name"] == "studio_journey"), None)
    assert studio_step is not None, "studio_journey step missing"
    assert studio_step["ok"] is True, f"studio_journey failed: {studio_step}"


def test_product_demo_runner_v2_portal_step_pass(tmp_path: Path) -> None:
    """Portal checks step reports ok=True."""
    from tools.product_demo_runner_v2 import run_demo

    doc = run_demo(workdir=tmp_path / "wd", json_path=tmp_path / "demo.json", md_path=tmp_path / "demo.md")

    portal_step = next((s for s in doc["steps"] if s["name"] == "portal_checks"), None)
    assert portal_step is not None, "portal_checks step missing"
    assert portal_step["ok"] is True, f"portal_checks failed: {portal_step}"
