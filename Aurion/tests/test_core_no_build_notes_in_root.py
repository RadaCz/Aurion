from __future__ import annotations

from pathlib import Path


def test_no_per_version_build_notes_in_repo_root() -> None:
    """Repo root must not contain per-version AURION_BUILD_V*.txt.

    Canon: build notes are consolidated into AURION_STATUS.md; legacy notes live in docs/build_notes_archive/.
    """

    repo_root = Path(__file__).resolve().parents[1]
    offenders = sorted(p.name for p in repo_root.glob("AURION_BUILD_V*.txt"))
    assert offenders == [], f"Found legacy build notes in repo root: {offenders}"

    # Ensure archive exists (for forensic traceability).
    archive_dir = repo_root / "docs" / "build_notes_archive"
    assert archive_dir.is_dir(), "Expected docs/build_notes_archive/ to exist"
