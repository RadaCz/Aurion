"""Contract test for studio_ux_proof_v1."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_studio_ux_proof_all_elements_found_v1(tmp_path: Path) -> None:
    """All required Studio UX elements are present in studio/ui sources."""
    from tools.studio_ux_proof_v1 import run_proof, REQUIRED_UX_ELEMENTS

    report_path = tmp_path / "studio_ux_proof_v1.json"
    doc = run_proof(report_path)

    assert report_path.exists(), "Report was not written"
    raw = json.loads(report_path.read_text(encoding="utf-8"))
    assert raw.get("schema") == "studio_ux_proof_v1"
    assert len(raw.get("elements") or []) == len(REQUIRED_UX_ELEMENTS)

    missing = doc.get("missing") or []
    assert missing == [], (
        f"Studio UX elements missing from ui/ sources: {missing}\n"
        "Add these to the Studio HTML/JS UI files."
    )
    assert doc.get("ok") is True
