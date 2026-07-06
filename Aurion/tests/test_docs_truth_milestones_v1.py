"""Consolidated milestone doc-truth guards (replaces test_docs_truth_v644/v656).

Fast checks that canonical entrypoints and KNOWN_ISSUES do not regress fixed drifts.
Historical version-specific files were merged to reduce suite noise.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def _norm(s: str) -> str:
    return " ".join(s.split())


def test_run_public_beta_cmd_points_at_play_html():
    src = _read("cmd_legacy/RUN_PUBLIC_BETA.cmd")
    assert "/play.html" in src
    assert "web_ui" not in src


def test_entrypoint_doc_canonical_player_path():
    doc = _read("PLAYER_CANONICAL_ENTRYPOINT.md")
    assert "legacy launcher (OPEN)" not in doc
    assert "play_html_golden_loop_gate_v1.py" in doc


def test_known_issues_fixed_items_stay_resolved():
    ki = _read("KNOWN_ISSUES.md")
    assert "Launcher ticker not guaranteed" not in ki
    assert "RESOLVED" in ki
    assert "Playwright real-click layer is still nice-to-have" not in ki
    assert "world liveness" in ki.lower() or "world liveness — RESOLVED" in ki


def test_known_issues_studio_ai_badge_not_open():
    ki = _norm(_read("KNOWN_ISSUES.md"))
    assert "Still OPEN: the Studio **UI AI-mode badge**" not in ki


def test_online_smoke_tool_names_canonical_player_ui():
    src = _read("tools/aurion_online_smoke_v2.py")
    assert "canonical_player_ui" in src
