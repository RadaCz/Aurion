"""630 — Unified Product Demo: one command prints AURION_PRODUCT_DEMO_PASS."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

pytestmark = [pytest.mark.slow_io]


def test_unified_product_demo_passes_v1(tmp_path: Path) -> None:
    """run_demo returns ok=True and verdict AURION_PRODUCT_DEMO_PASS."""
    from tools.unified_product_demo_v1 import run_demo

    doc = run_demo(
        workdir=tmp_path / "demo_wd",
        report_path=tmp_path / "demo_report.json",
    )

    assert (tmp_path / "demo_report.json").exists()
    assert doc.get("verdict") == "AURION_PRODUCT_DEMO_PASS", (
        f"Demo did not pass.\nfailed_checks={doc.get('failed_checks')}\n"
        + "\n".join(
            f"  {s['section']}: ok={s['ok']} failed={s.get('failed', [])}"
            for s in doc.get("sections", [])
        )
    )
    assert doc.get("ok") is True
    assert doc.get("failed_checks") == []


def test_unified_product_demo_report_schema_v1(tmp_path: Path) -> None:
    """Report has correct schema and all three sections."""
    from tools.unified_product_demo_v1 import run_demo

    run_demo(workdir=tmp_path / "demo_wd", report_path=tmp_path / "demo.json")

    raw = json.loads((tmp_path / "demo.json").read_text(encoding="utf-8"))
    assert raw.get("schema") == "unified_product_demo_v1"
    sections = {s["section"] for s in raw.get("sections", [])}
    assert "game" in sections, "game section missing from report"
    assert "studio" in sections, "studio section missing from report"
    assert "portal" in sections, "portal section missing from report"


def test_unified_product_demo_game_section_pass_v1(tmp_path: Path) -> None:
    """Game section reports ok=True."""
    from tools.unified_product_demo_v1 import run_demo

    doc = run_demo(workdir=tmp_path / "demo_wd", report_path=tmp_path / "demo.json")

    game_sec = next((s for s in doc.get("sections", []) if s["section"] == "game"), None)
    assert game_sec is not None, "game section missing"
    assert game_sec.get("ok") is True, (
        f"game section failed: {game_sec.get('failed', game_sec.get('error'))}"
    )


def test_unified_product_demo_studio_section_pass_v1(tmp_path: Path) -> None:
    """Studio section reports ok=True."""
    from tools.unified_product_demo_v1 import run_demo

    doc = run_demo(workdir=tmp_path / "demo_wd", report_path=tmp_path / "demo.json")

    studio_sec = next((s for s in doc.get("sections", []) if s["section"] == "studio"), None)
    assert studio_sec is not None, "studio section missing"
    assert studio_sec.get("ok") is True, (
        f"studio section failed: {studio_sec.get('failed', studio_sec.get('error'))}"
    )


def test_unified_product_demo_portal_section_pass_v1(tmp_path: Path) -> None:
    """Portal section reports ok=True (proofs hub exists)."""
    from tools.unified_product_demo_v1 import run_demo

    doc = run_demo(workdir=tmp_path / "demo_wd", report_path=tmp_path / "demo.json")

    portal_sec = next((s for s in doc.get("sections", []) if s["section"] == "portal"), None)
    assert portal_sec is not None, "portal section missing"
    assert portal_sec.get("ok") is True, (
        f"portal section failed: {portal_sec.get('failed')}"
    )


def test_cmd_launcher_exists_v1() -> None:
    """RUN_AURION_PRODUCT_DEMO.cmd launcher exists at repo root."""
    from tests._helpers.cmd_text import read_root_cmd, root_cmd_exists

    assert root_cmd_exists("RUN_AURION_PRODUCT_DEMO.cmd"), "RUN_AURION_PRODUCT_DEMO.cmd not found at repo root"
    src = read_root_cmd("RUN_AURION_PRODUCT_DEMO.cmd")
    assert "unified_product_demo_v1.py" in src, ".cmd does not call unified_product_demo_v1.py"
    assert "AURION_PRODUCT_DEMO_PASS" in src, ".cmd does not mention AURION_PRODUCT_DEMO_PASS"
