"""v707 — reports/ must not contain runtime scratch workdirs."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"

SCRATCH_PATTERNS = (
    "_gate_tmp",
    "game_work",
)


def test_reports_no_gate_tmp_scratch():
    if not REPORTS.is_dir():
        return
    offenders = []
    for p in REPORTS.rglob("*"):
        rel = p.relative_to(REPORTS).as_posix()
        for pat in SCRATCH_PATTERNS:
            if pat in rel:
                offenders.append(rel)
                break
    assert not offenders, (
        "Runtime scratch must not live under reports/. "
        f"Move to _aurion_work_root/ and gitignore. Found: {offenders[:20]}"
    )
