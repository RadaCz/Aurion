"""v699 — single primary CTA contract (taskmaster is authority)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_build_queue_idle_has_no_primary_cta():
    src = _read("js/build_queue_dock.js")
    assert 'data-testid="build-queue-cta"' not in src


def test_reports_empty_does_not_duplicate_flow_primary():
    src = _read("js/reports.js")
    assert "wireReportsEmptyCta" in src
    # empty state must not wire primary available_actions build/train as gold CTA
    assert "primary.enabled" not in src or "resolveLabel(primary)" not in src


def test_onboard_spotlights_taskmaster():
    src = _read("js/onboard_play.js")
    assert 'data-testid="taskmaster-cta"' in src


def test_flow_primary_action_unifies_chip_and_taskmaster():
    shell = _read("js/shell.js")
    chip = _read("js/next_action_chip.js")
    task = _read("js/taskmaster_dock.js")
    assert "function flowPrimaryAction" in shell
    assert "flowPrimaryAction" in chip
    assert "flowPrimaryAction" in task
    assert "a.primary||a.recommended" in shell.split("function flowPrimaryAction")[1][:500]
