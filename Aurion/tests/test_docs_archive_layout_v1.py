"""Archive layout guards — historical docs must not live in active paths."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE_DEV = ROOT / "docs" / "archive" / "development-v8-v36"
ARCHIVE_AGENT = ROOT / "docs" / "archive" / "agent-reports"
V_RE = re.compile(r"^V\d+", re.I)
# Active ops index stubs may live at docs root; full V8–V36 specs stay in archive.
DOCS_ROOT_V_STUB_ALLOW = frozenset({"V32_UI_RUNTIME_FLOW_GATE.md"})


def test_v8_v36_docs_not_in_docs_root():
    offenders = [
        p.name
        for p in (ROOT / "docs").glob("V*.md")
        if V_RE.match(p.name) and p.name not in DOCS_ROOT_V_STUB_ALLOW
    ]
    assert offenders == [], f"move to archive: {offenders}"


def test_agent_reports_not_in_repo_root():
    offenders = list(ROOT.glob("V*_AGENT_REPORT.md"))
    assert offenders == [], f"move to docs/archive/agent-reports: {[p.name for p in offenders]}"


def test_archive_folders_populated():
    assert len(list(ARCHIVE_DEV.glob("*.md"))) >= 40
    assert len(list(ARCHIVE_AGENT.glob("*.md"))) >= 20


def test_playtest_and_release_reports_split():
    assert (ROOT / "reports/playtests/HUMAN_PLAYTEST_5P_V666.md").is_file()
    assert (ROOT / "reports/playtests/HUMAN_PLAYTEST_15MIN_V669.md").is_file()
    assert (ROOT / "reports/releases/OPEN_ALPHA_PHASES_COMPLETE_V666.md").is_file()
