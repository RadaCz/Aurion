from __future__ import annotations

"""Build a single zip bundle that can be sent to anyone.

Contents:
- dist/Aurion_RC1.zip
- README_QUICKSTART.txt
- KNOWN_ISSUES.md
- CHANGELOG.md
- dist/rc_manifest.json

Deterministic:
- fixed zip timestamps
- sorted file order
"""

import argparse
import zipfile
from pathlib import Path
from typing import List, Tuple

from tools.release.build_rc_bundle import build_rc_bundle

_FIXED_ZIP_DT = (1980, 1, 1, 0, 0, 0)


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


def build_public_demo_bundle(*, repo_root: Path, dist_dir: Path) -> Path:
    dist_dir.mkdir(parents=True, exist_ok=True)
    rc_zip = build_rc_bundle(repo_root=repo_root, dist_dir=dist_dir, rc_label="RC1")

    required = [
        repo_root / "README_QUICKSTART.txt",
        repo_root / "KNOWN_ISSUES.md",
        repo_root / "CHANGELOG.md",
        dist_dir / "rc_manifest.json",
        rc_zip,
    ]
    for p in required:
        if not p.is_file():
            raise FileNotFoundError(str(p))

    out_zip = dist_dir / "Aurion_PUBLIC_DEMO.zip"
    inputs = [(p, p.name if p != rc_zip else "Aurion_RC1.zip") for p in required]
    inputs_sorted = sorted(inputs, key=lambda t: t[1])
    _write_zip(inputs_sorted, out_zip)
    return out_zip


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dist-dir", default="dist")
    args = ap.parse_args()

    repo_root = Path(__file__).resolve().parents[2]
    dist_dir = Path(str(args.dist_dir))
    build_public_demo_bundle(repo_root=repo_root, dist_dir=dist_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
