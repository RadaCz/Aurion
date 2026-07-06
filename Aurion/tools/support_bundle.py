from __future__ import annotations

"""Support bundle export (deterministic zip).

Purpose:
- Friend-test / beta UX: one click download with enough data to debug.
- Must not depend on wall-clock.
- Must not include nondeterministic ordering.

The bundle is bounded (max files) and sorted for determinism.
"""

import hashlib
import json
import zipfile
from pathlib import Path
from typing import Dict, List, Tuple

from aurion_core.canonical_json import canonical_dumps

_FIXED_ZIP_DT = (1980, 1, 1, 0, 0, 0)


def _sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _safe_read_text(p: Path) -> str:
    return p.read_text(encoding="utf-8", errors="replace")


def _collect_paths(workdir: Path) -> List[Path]:
    roots = [
        workdir / "truth",
        workdir / "ops",
        workdir / "reports",
        workdir / "logs",
        workdir,
    ]
    out: List[Path] = []
    for r in roots:
        if not r.exists() or not r.is_dir():
            continue
        for fp in sorted(r.rglob("*"), key=lambda p: p.as_posix()):
            if not fp.is_file():
                continue
            rel = fp.relative_to(workdir).as_posix()
            # Avoid large caches and secrets.
            if "/__pycache__/" in rel or rel.endswith(".pyc"):
                continue
            if rel.startswith(".git/"):
                continue
            out.append(fp)

    # Deterministic cap
    cap = 200
    return out[:cap]


def build_support_bundle(*, workdir: str, repo_root: str, player_id: str) -> Dict[str, object]:
    wd = Path(workdir)
    rr = Path(repo_root)
    wd.mkdir(parents=True, exist_ok=True)

    files = _collect_paths(wd)

    meta = {
        "schema": "support_bundle_meta_v1",
        "player_id": str(player_id),
        "workdir_rel": wd.name,
        "files_total": int(len(files)),
        "notes": [
            "deterministic zip: fixed timestamps + sorted paths",
            "bounded: max 200 files",
        ],
    }

    out_dir = wd / "ops"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_zip = out_dir / "support_bundle.zip"
    tmp = out_zip.with_suffix(out_zip.suffix + ".tmp")
    if tmp.exists():
        try:
            tmp.unlink()
        except OSError:
            pass

    with zipfile.ZipFile(tmp, mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        # meta first
        meta_bytes = canonical_dumps(meta).encode("utf-8")
        info = zipfile.ZipInfo("support/meta.json", date_time=_FIXED_ZIP_DT)
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = (0o644 & 0xFFFF) << 16
        z.writestr(info, meta_bytes)

        for fp in files:
            rel = fp.relative_to(wd).as_posix()
            arc = f"workdir/{rel}"
            info = zipfile.ZipInfo(arc, date_time=_FIXED_ZIP_DT)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o644 & 0xFFFF) << 16
            z.writestr(info, fp.read_bytes())

        # Include repo identity pointers (no full repo dump)
        status_path = rr / "AURION_STATUS.md"
        if status_path.is_file():
            b = status_path.read_bytes()
            info = zipfile.ZipInfo("repo/AURION_STATUS.md", date_time=_FIXED_ZIP_DT)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o644 & 0xFFFF) << 16
            z.writestr(info, b)
        for p in sorted(rr.glob("AURION_VERSION_V*.txt"), key=lambda p: p.as_posix()):
            b = p.read_bytes()
            info = zipfile.ZipInfo(f"repo/{p.name}", date_time=_FIXED_ZIP_DT)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o644 & 0xFFFF) << 16
            z.writestr(info, b)

    if out_zip.exists():
        out_zip.unlink()
    tmp.replace(out_zip)

    out_bytes = out_zip.read_bytes()
    return {
        "ok": True,
        "schema": "support_bundle_result_v1",
        "path": str(out_zip),
        "sha256": _sha256_bytes(out_bytes),
        "bytes": int(len(out_bytes)),
    }
