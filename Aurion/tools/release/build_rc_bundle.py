from __future__ import annotations

"""Build deterministic RC bundle artifact.

Outputs (dist/):
  - Aurion_RC0.zip or Aurion_RC1.zip
  - rc_manifest.json
  - VERSION.txt
  - VERIFY_RC.cmd
  - CHANGELOG.md (snapshot)

Determinism:
  - fixed zip timestamps + perms
  - sorted file order
  - manifest contains no wall-clock

This tool is intentionally gitless: it derives version id from AURION_VERSION_V*.txt markers.
"""

import argparse
import hashlib
import zipfile
from pathlib import Path
from typing import List, Tuple

from tools.release.rc_manifest import write_rc_manifest_v1

_FIXED_ZIP_DT = (1980, 1, 1, 0, 0, 0)


def _latest_version_id(repo_root: Path) -> str:
    latest = 0
    for p in sorted(repo_root.glob("AURION_VERSION_V*.txt"), key=lambda x: x.as_posix()):
        raw = p.name.replace("AURION_VERSION_V", "").replace(".txt", "")
        if raw.isdigit():
            latest = max(latest, int(raw))
    return f"v{latest}" if latest > 0 else "v0"


def _iter_rc_inputs(repo_root: Path) -> List[Tuple[Path, str]]:
    """Stable file set for RC zip (server + UIs + scripts)."""
    include_roots = [
        repo_root / "aurion_core",
        repo_root / "game",
        repo_root / "clients",
        repo_root / "studio",
        repo_root / "tools",
    ]
    include_files = [
        repo_root / "AURION_START.cmd",
        repo_root / "START_AAA_PORTAL.cmd",
        repo_root / "START_AURION_SERVER.cmd",
        repo_root / "START_AURION_SERVER_NO_CLEAN.cmd",
        repo_root / "RUN_BETA.cmd",
        repo_root / "VERIFY.cmd",
        repo_root / "VERIFY_BETA_HEALTH.cmd",
        repo_root / "VERIFY_BETA_AUTO60.cmd",
        repo_root / "RUN_TESTS_SMOKE.cmd",
        repo_root / "RUN_TESTS_SMOKE_T0.cmd",
        repo_root / "RUN_TESTS_SMOKE_T1.cmd",
        repo_root / "play.py",
        repo_root / "README.md",
        repo_root / "AURION_STATUS.md",
        repo_root / "CHANGELOG.md",
        repo_root / "KNOWN_ISSUES.md",
        repo_root / "README_QUICKSTART.txt",
        repo_root / "START_SEASON0.cmd",
        repo_root / "END_SEASON0.cmd",
    ]

    files: List[Tuple[Path, str]] = []
    for root in include_roots:
        if not root.is_dir():
            continue
        for fp in sorted(root.rglob("*"), key=lambda p: p.as_posix()):
            if not fp.is_file():
                continue
            rel = fp.relative_to(repo_root).as_posix()
            if "/__pycache__/" in rel or rel.endswith(".pyc"):
                continue
            if rel.startswith("tests/") or rel.startswith("tests_longrun/"):
                continue
            files.append((fp, rel))

    for fp in include_files:
        if fp.is_file():
            files.append((fp, fp.relative_to(repo_root).as_posix()))

    uniq = {}
    for fp, rel in files:
        uniq[rel] = fp
    out = [(uniq[rel], rel) for rel in sorted(uniq.keys())]
    return out


def _write_zip(inputs: List[Tuple[Path, str]], out_zip: Path) -> None:
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_zip.with_suffix(out_zip.suffix + ".tmp")
    if tmp.exists():
        try:
            tmp.unlink()
        except OSError:
            pass

    with zipfile.ZipFile(tmp, mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for fp, rel in inputs:
            info = zipfile.ZipInfo(rel, date_time=_FIXED_ZIP_DT)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o644 & 0xFFFF) << 16
            z.writestr(info, fp.read_bytes())

    if out_zip.exists():
        out_zip.unlink()
    tmp.replace(out_zip)


def build_rc_bundle(*, repo_root: Path, dist_dir: Path, rc_label: str) -> Path:
    dist_dir.mkdir(parents=True, exist_ok=True)
    rc_label = str(rc_label).strip().upper()
    if rc_label not in ("RC0", "RC1"):
        raise ValueError("rc_label must be RC0 or RC1")

    version_id = _latest_version_id(repo_root)
    (dist_dir / "VERSION.txt").write_text(version_id + "\n", encoding="utf-8")

    verify = (
        "@echo off\n"
        "setlocal enableextensions\n"
        "echo [RC] verifying python import...\n"
        "python -c \"import clients.game_api.service\"\n"
        "if not \"%ERRORLEVEL%\"==\"0\" exit /b %ERRORLEVEL%\n"
        "echo [RC] OK\n"
    )
    (dist_dir / "VERIFY_RC.cmd").write_text(verify, encoding="utf-8")

    changelog = repo_root / "CHANGELOG.md"
    if not changelog.is_file():
        fallback = repo_root / "AURION_STATUS.md"
        changelog.write_text(fallback.read_text(encoding="utf-8"), encoding="utf-8")
    (dist_dir / "CHANGELOG.md").write_text(changelog.read_text(encoding="utf-8"), encoding="utf-8")

    out_zip = dist_dir / f"Aurion_{rc_label}.zip"
    inputs = _iter_rc_inputs(repo_root)
    _write_zip(inputs, out_zip)

    write_rc_manifest_v1(repo_root=repo_root, dist_dir=dist_dir, out_path=dist_dir / "rc_manifest.json")
    return out_zip


def build_rc_bundle_rc0(*, repo_root: Path, dist_dir: Path) -> Path:
    return build_rc_bundle(repo_root=repo_root, dist_dir=dist_dir, rc_label="RC0")


def build_rc_bundle_rc1(*, repo_root: Path, dist_dir: Path) -> Path:
    return build_rc_bundle(repo_root=repo_root, dist_dir=dist_dir, rc_label="RC1")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dist-dir", default="dist")
    ap.add_argument("--rc", default="RC0", help="RC label: RC0 or RC1")
    args = ap.parse_args()

    repo_root = Path(__file__).resolve().parents[2]
    dist = Path(str(args.dist_dir))
    build_rc_bundle(repo_root=repo_root, dist_dir=dist, rc_label=str(args.rc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
