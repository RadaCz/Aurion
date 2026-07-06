"""638+639 — Closed Alpha Evidence Pack + Known Limitations Page."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_closed_alpha_evidence_pack_overall_ok_v1(tmp_path: Path) -> None:
    """Evidence pack reports overall_ok=True with GREEN matrix."""
    from tools.closed_alpha_evidence_pack_v1 import build_evidence

    doc = build_evidence(
        report_json=tmp_path / "evidence.json",
        report_md=tmp_path / "evidence.md",
    )

    assert (tmp_path / "evidence.json").exists()
    assert (tmp_path / "evidence.md").exists()
    assert doc["overall_ok"] is True, (
        f"Evidence pack not ok: matrix={doc['beta_readiness_matrix'].get('overall')} "
        f"pytest={doc['pytest_gate']}"
    )


def test_closed_alpha_evidence_pack_schema_v1(tmp_path: Path) -> None:
    """Report has correct schema with all required fields."""
    from tools.closed_alpha_evidence_pack_v1 import build_evidence

    build_evidence(report_json=tmp_path / "e.json", report_md=tmp_path / "e.md")

    raw = json.loads((tmp_path / "e.json").read_text(encoding="utf-8"))
    assert raw.get("schema") == "closed_alpha_evidence_638"
    assert raw.get("date"), "date missing"
    assert isinstance(raw.get("known_limitations"), list) and len(raw["known_limitations"]) >= 5
    assert isinstance(raw.get("skipped_tests"), list)
    assert "manual_checklist" in raw
    assert "pytest_gate" in raw
    assert "beta_readiness_matrix" in raw


def test_closed_alpha_evidence_pack_known_limitations_v1(tmp_path: Path) -> None:
    """Evidence pack lists known limitations including PvP, DAO, Studio, Telegram."""
    from tools.closed_alpha_evidence_pack_v1 import build_evidence

    doc = build_evidence(report_json=tmp_path / "e.json", report_md=tmp_path / "e.md")

    lims = " ".join(doc["known_limitations"]).lower()
    for keyword in ("pvp", "dao", "studio", "telegram", "mafia"):
        assert keyword in lims, f"Known limitations missing {keyword!r}"


def test_closed_alpha_evidence_pack_md_has_limitations_v1(tmp_path: Path) -> None:
    """Markdown report contains Known Limitations section."""
    from tools.closed_alpha_evidence_pack_v1 import build_evidence

    build_evidence(report_json=tmp_path / "e.json", report_md=tmp_path / "e.md")

    md = (tmp_path / "e.md").read_text(encoding="utf-8")
    assert "Known Limitations" in md
    assert "PvP" in md or "pvp" in md.lower()


def test_closed_alpha_evidence_does_not_contradict_game_mvp_matrix_v1(tmp_path: Path) -> None:
    """Evidence Reconciliation Gate (Patch 672).

    The evidence pack's known_limitations must never claim a system is
    'not yet implemented' that the Game MVP Matrix reports as implemented.
    """
    from tools.closed_alpha_evidence_pack_v1 import build_evidence

    matrix_path = ROOT / "reports" / "game_mvp_matrix_650.json"
    if not matrix_path.exists():
        pytest.skip("game_mvp_matrix_650.json not generated — nothing to reconcile")

    matrix = json.loads(matrix_path.read_text(encoding="utf-8"))
    results = matrix.get("results") or []
    implemented = {
        str(r.get("slug") or "")
        for r in results
        if isinstance(r, dict) and r.get("ok") is True
    }

    doc = build_evidence(report_json=tmp_path / "e.json", report_md=tmp_path / "e.md")
    limitations = "\n".join(str(x) for x in doc.get("known_limitations", []))

    # Map matrix slug fragment -> forbidden "not yet implemented" phrase.
    contradictions = [
        ("research", "Research: not yet implemented"),
        ("crafting", "Crafting/Shards: not yet implemented"),
        ("hero",     "Hero: not yet implemented"),
    ]
    for fragment, forbidden in contradictions:
        is_implemented = any(fragment in slug for slug in implemented)
        if is_implemented:
            assert forbidden not in limitations, (
                f"Evidence pack contradicts Game MVP Matrix: matrix marks {fragment!r} "
                f"implemented but limitations still say {forbidden!r}"
            )


def test_closed_alpha_evidence_reconciliation_flag_set_v1(tmp_path: Path) -> None:
    """Evidence pack records that limitations were reconciled with the matrix."""
    from tools.closed_alpha_evidence_pack_v1 import build_evidence

    doc = build_evidence(report_json=tmp_path / "e.json", report_md=tmp_path / "e.md")
    assert doc.get("limitations_reconciled_with_matrix") is True
    assert "game_mvp_matrix" in doc


def test_portal_has_limitations_section_v1() -> None:
    """Portal landing has #limitationsSection with PvP, DAO, Studio, Telegram entries (Patch 639)."""
    index = ROOT / "aurion_web" / "index.html"
    assert index.exists()
    src = index.read_text(encoding="utf-8")
    assert 'id="limitationsSection"' in src, "missing #limitationsSection"
    for kw in ("PvP", "DAO", "Studio", "Telegram"):
        assert kw in src, f"limitationsSection missing {kw!r}"


def test_portal_limitations_has_no_public_launch_notice_v1() -> None:
    """Portal limitations section states no public launch."""
    src = (ROOT / "aurion_web" / "index.html").read_text(encoding="utf-8")
    assert "no public launch" in src.lower() or "closed alpha" in src.lower(), \
        "portal missing 'no public launch' or 'closed alpha' notice"
