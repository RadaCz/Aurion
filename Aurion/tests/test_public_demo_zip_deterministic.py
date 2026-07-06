from __future__ import annotations

import hashlib
from pathlib import Path
import tempfile
import zipfile

import pytest


@pytest.mark.t0
def test_public_demo_zip_deterministic() -> None:
    """build_public_demo_zip must produce byte-identical output across runs.

    Built from a hermetic synthetic tree (NOT the live repo). The earlier
    variant zipped ``repo_root`` twice; under ``pytest -n auto`` other workers
    write into non-excluded repo dirs (reports/, workdir/, data/, ...) between
    the two builds, so the bytes differed and the determinism check flaked.
    A fixed synthetic input isolates the determinism of the builder itself and
    additionally verifies the exclusion rules.
    """
    from scripts.release.build_public_demo_zip import build_public_demo_zip

    with tempfile.TemporaryDirectory() as td:
        tdp = Path(td)
        src = tdp / "repo"
        (src / "pkg" / "sub").mkdir(parents=True)
        (src / "README.md").write_text("# demo\n", encoding="utf-8")
        (src / "pkg" / "a.py").write_text("print('a')\n", encoding="utf-8")
        (src / "pkg" / "sub" / "b.txt").write_text("ćžš unicode\n", encoding="utf-8")
        # Artifacts that the builder must exclude:
        (src / "tests").mkdir()
        (src / "tests" / "t.py").write_text("x = 1\n", encoding="utf-8")
        (src / "pkg" / "__pycache__").mkdir()
        (src / "pkg" / "__pycache__" / "a.cpython-310.pyc").write_bytes(b"\x00\x01")
        (src / "logs").mkdir()
        (src / "logs" / "run.log").write_text("noise\n", encoding="utf-8")

        out1 = tdp / "a.zip"
        out2 = tdp / "b.zip"
        build_public_demo_zip(repo_root=src, out_zip=out1)
        build_public_demo_zip(repo_root=src, out_zip=out2)

        h1 = hashlib.sha256(out1.read_bytes()).hexdigest()
        h2 = hashlib.sha256(out2.read_bytes()).hexdigest()
        assert h1 == h2, "public demo ZIP must be deterministic"

        with zipfile.ZipFile(out1) as zf:
            names = set(zf.namelist())

        assert "README.md" in names
        assert "pkg/a.py" in names
        assert "pkg/sub/b.txt" in names
        assert not any(n.startswith("tests/") for n in names)
        assert not any(n.startswith("logs/") for n in names)
        assert not any("__pycache__" in n for n in names)
        assert not any(n.endswith(".pyc") for n in names)
