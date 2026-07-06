from __future__ import annotations

from pathlib import Path


def test_aurion_status_is_current_v1() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    status_path = repo_root / "AURION_STATUS.md"
    assert status_path.is_file(), "AURION_STATUS.md must exist at repo root"

    text = status_path.read_text(encoding="utf-8")
    version_markers = list(repo_root.glob("AURION_VERSION_V*.txt"))
    assert version_markers, "At least one AURION_VERSION_V*.txt marker must exist"

    versions: list[int] = []
    for p in version_markers:
        name = p.name
        # e.g. AURION_VERSION_V263.txt
        parts = name.replace("AURION_VERSION_V", "").replace(".txt", "")
        if parts.isdigit():
            versions.append(int(parts))

    assert versions, "At least one numeric AURION_VERSION_V*.txt marker must exist"
    latest = max(versions)

    assert f"Last update: v{latest}" in text, "AURION_STATUS.md must be updated to the latest version marker"

    # Enforce that the practical release routine is maintained.
    assert "Release routine" in text, "AURION_STATUS.md must include the release routine section"
    assert "python -m tools.scoreboard_verify" in text, "AURION_STATUS.md must reference scoreboard_verify usage"
