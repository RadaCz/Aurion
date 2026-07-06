from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

from tools.game_export_bundle_v1 import export_game_export_bundle_v1


def _sha256_bytes(data: bytes) -> str:
    h = hashlib.sha256()
    h.update(data)
    return h.hexdigest()


def test_game_export_bundle_includes_index_and_artifacts_v1(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[1]
    work_root = tmp_path / "work"
    work_root.mkdir(parents=True, exist_ok=True)

    bundle_path, _report_path = export_game_export_bundle_v1(repo_root=repo_root, work_root=work_root)
    assert bundle_path.exists()

    # Ensure required paths exist in zip.
    with zipfile.ZipFile(bundle_path, mode="r") as z:
        names = sorted(z.namelist())
        assert "game_index.json" in names
        assert "game_world_snapshot.json" in names
        artifacts = [n for n in names if n.startswith("artifacts/") and not n.endswith("/")]
        assert "artifacts/index.json" in artifacts
        assert "artifacts/battle_replays.json" in artifacts
        assert "artifacts/economy_ledger.json" in artifacts
        assert "artifacts/map_tiles.json" in artifacts

        # game_index.json must match the on-disk index bytes (exported to work_root).
        index_disk = (work_root / "game" / "out" / "game_index.json").read_bytes()
        index_zip = z.read("game_index.json")
        assert index_zip == index_disk

        # game_world_snapshot.json must match the on-disk snapshot bytes.
        snap_disk = (work_root / "game" / "out" / "game_world_snapshot.json").read_bytes()
        snap_zip = z.read("game_world_snapshot.json")
        assert snap_zip == snap_disk

        # Index must be canonical JSON and must list artifacts with valid sha256/bytes.
        obj = json.loads(index_zip.decode("utf-8"))
        assert isinstance(obj, dict)
        assert obj.get("schema") == "game_artifact_index_v1"
        index_items = obj.get("index")
        assert isinstance(index_items, list)
        paths = [str(it.get("path") or "") for it in index_items if isinstance(it, dict)]
        assert paths == sorted(paths)
        for p in paths:
            assert "\\" not in p

        # Validate that listed files match the on-disk artifacts.
        for it in index_items:
            assert isinstance(it, dict)
            rel = str(it.get("path") or "")
            sha = str(it.get("sha256") or "")
            nbytes = int(it.get("bytes") or 0)
            assert rel.startswith("artifacts/")
            fp = work_root / "game" / "out" / Path(rel)
            data = fp.read_bytes()
            assert len(data) == nbytes
            assert _sha256_bytes(data) == sha