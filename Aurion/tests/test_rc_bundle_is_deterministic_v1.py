from __future__ import annotations

import hashlib
import tempfile
from pathlib import Path

from aurion_core.canonical_json import canonical_dumps
from tools.release.build_rc_bundle import build_rc_bundle_rc0
from tools.release.rc_manifest import build_rc_manifest_v1


def _sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    h.update(p.read_bytes())
    return h.hexdigest()


def test_rc_bundle_is_deterministic_v1() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory() as d1, tempfile.TemporaryDirectory() as d2:
        dist1 = Path(d1) / 'dist'
        dist2 = Path(d2) / 'dist'

        z1 = build_rc_bundle_rc0(repo_root=repo_root, dist_dir=dist1)
        z2 = build_rc_bundle_rc0(repo_root=repo_root, dist_dir=dist2)

        m1 = build_rc_manifest_v1(repo_root=repo_root, dist_dir=dist1)
        m2 = build_rc_manifest_v1(repo_root=repo_root, dist_dir=dist2)

        assert canonical_dumps(m1) == canonical_dumps(m2)
        assert _sha256_file(z1) == _sha256_file(z2)
