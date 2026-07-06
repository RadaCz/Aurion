from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def test_freeze_manifest_verify_passes() -> None:
    """Freeze manifest must verify against docs/GOLD_0.md.

    This test prevents silent drift between the checkpoint manifest and the
    critical-zone files it is supposed to pin.
    """

    repo_root = Path(__file__).resolve().parents[1]
    proc = subprocess.run(
        [sys.executable, "scripts/freeze_manifest.py", "--verify"],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
    )

    # Diagnostic surface on failure.
    if proc.returncode != 0:
        msg = (
            "freeze_manifest.py --verify failed\n"
            f"returncode={proc.returncode}\n"
            "--- stdout ---\n"
            f"{proc.stdout}\n"
            "--- stderr ---\n"
            f"{proc.stderr}\n"
        )
        raise AssertionError(msg)

    assert "Manifest verification PASS" in proc.stdout
