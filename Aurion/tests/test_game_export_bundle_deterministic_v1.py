from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _run_export(work_root: Path) -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "tools.game_export_bundle_v1", "--work-root", str(work_root)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout


def test_game_export_bundle_deterministic_v1(tmp_path: Path) -> None:
    work_root = tmp_path / "work"
    work_root.mkdir(parents=True, exist_ok=True)

    # Run 1
    _run_export(work_root)
    zip_path_1 = work_root / "exports" / "game_mvp_v1.zip"
    report_path_1 = work_root / "reports" / "game_export_bundle.json"
    assert zip_path_1.is_file()
    assert report_path_1.is_file()

    zip_sha_1 = _sha256_file(zip_path_1)
    report_bytes_1 = report_path_1.read_bytes()

    # Run 2 (same work_root)
    _run_export(work_root)
    zip_path_2 = work_root / "exports" / "game_mvp_v1.zip"
    report_path_2 = work_root / "reports" / "game_export_bundle.json"
    assert zip_path_2.is_file()
    assert report_path_2.is_file()

    zip_sha_2 = _sha256_file(zip_path_2)
    report_bytes_2 = report_path_2.read_bytes()

    # Deterministic: report JSON bytes identical.
    assert report_bytes_1 == report_bytes_2

    # Deterministic: ZIP sha256 identical.
    assert zip_sha_1 == zip_sha_2

    # No Windows backslashes in report paths.
    payload = json.loads(report_bytes_2.decode("utf-8"))
    assert "\\" not in payload.get("bundle_path", "")

    # ZIP entries must be lexicographically sorted.
    with zipfile.ZipFile(zip_path_2, "r") as z:
        names = z.namelist()
    assert names == sorted(names)

