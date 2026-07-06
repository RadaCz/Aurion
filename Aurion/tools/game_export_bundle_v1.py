from __future__ import annotations

"""Game Export Bundle V1.

Creates a deterministic, hashable game deliverable bundle.

Outputs:
  - work_root/exports/game_mvp_v1.zip
  - work_root/reports/game_export_bundle.json

Determinism:
  - stable input file set (repo assets only)
  - sorted file order
  - fixed zip timestamps
  - canonical JSON serialization
  - no environment-dependent values
"""

import hashlib
import os
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Tuple

from aurion_core.canonical_json import canonical_dumps


_FIXED_ZIP_DT: Tuple[int, int, int, int, int, int] = (1980, 1, 1, 0, 0, 0)


def _sha256_bytes(data: bytes) -> str:
    h = hashlib.sha256()
    h.update(data)
    return h.hexdigest()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _iter_repo_input_files(repo_root: Path) -> List[Path]:
    """Return the stable, sorted list of input files to include in the bundle."""
    candidates: List[Path] = []

    # Stable, read-only assets. Keep this minimal and deterministic.
    include_roots: List[Path] = [
        repo_root / "game" / "mvp",
        repo_root / "game" / "content",
        repo_root / "game" / "config",
        repo_root / "game" / "schemas",
    ]

    include_files: List[Path] = [
        repo_root / "game" / "errors.json",
        repo_root / "game" / "README.md",
        repo_root / "game" / "LOCKS.md",
        repo_root / "game" / "CANON_GAME_CORE.md",
        repo_root / "game" / "COMMANDS.md",
    ]

    for p in include_roots:
        if p.is_dir():
            paths = sorted(p.rglob("*"), key=lambda p: p.as_posix())
            for fp in paths:
                if fp.is_file():
                    # Exclude Python cache artifacts for determinism (pyc embeds build metadata and may appear during export).
                    if "__pycache__" in fp.parts or fp.suffix == ".pyc":
                        continue
                    candidates.append(fp)

    for fp in include_files:
        if fp.is_file():
            candidates.append(fp)

    # Deterministic order: sort by repo-relative posix path.
    return sorted(set(candidates), key=lambda x: x.relative_to(repo_root).as_posix())


def _iter_work_artifacts(*, work_root: Path) -> List[Tuple[Path, str]]:
    """Return [(source_path, zip_rel_posix)] for work_root-produced artifacts.

    v246+: include game_index.json, game_world_snapshot.json and artifacts/*.
    v250+: include required MVP_READY reports under reports/.
    """
    out_root = work_root / "game" / "out"
    index_path = out_root / "game_index.json"
    snapshot_path = out_root / "game_world_snapshot.json"
    # v251+: payload artifacts are exported under game/out but must be zipped
    # under a stable top-level "artifacts/" prefix.
    artifacts_dir = work_root / "game" / "out" / "artifacts"

    items: List[Tuple[Path, str]] = []
    if index_path.is_file():
        items.append((index_path, "game_index.json"))

    if snapshot_path.is_file():
        items.append((snapshot_path, "game_world_snapshot.json"))

    if artifacts_dir.is_dir():
        paths = sorted(artifacts_dir.rglob("*"), key=lambda p: p.as_posix())
        for p in paths:
            if not p.is_file():
                continue
            rel = p.relative_to(artifacts_dir).as_posix()
            items.append((p, f"artifacts/{rel}"))

    # v250: include MVP_READY pipeline reports (written into work_root/reports).
    reports_root = work_root / "reports"
    for name in [
        "game_battle_replays.json",
        "game_economy_ledger.json",
        "game_map_tiles.json",
    ]:
        rp = reports_root / name
        if rp.is_file():
            items.append((rp, (Path("reports") / name).as_posix()))

    # Deterministic order by zip path.
    return sorted(items, key=lambda t: str(t[1]))


def compute_game_export_inputs_hash(*, repo_root: Path) -> str:
    files = _iter_repo_input_files(repo_root)
    manifest: List[Dict[str, str]] = []
    for fp in files:
        rel = fp.relative_to(repo_root).as_posix()
        manifest.append({"path": rel, "sha256": _sha256_file(fp)})
    return _sha256_bytes(canonical_dumps({"files": manifest}).encode("utf-8"))


def _write_deterministic_zip(*, repo_root: Path, inputs: List[Tuple[Path, str]], out_zip: Path) -> None:
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    tmp_zip = out_zip.with_suffix(out_zip.suffix + ".tmp")
    if tmp_zip.exists():
        try:
            tmp_zip.unlink()
        except OSError:
            pass

    # Always overwrite atomically.
    # The export endpoint is exercised by several xdist HTTP tests on Windows.
    # ZIP_STORED keeps the bundle deterministic while avoiding CPU-heavy
    # compression stalls that can exceed the 5s HTTP test timeout under IO load.
    with zipfile.ZipFile(tmp_zip, mode="w", compression=zipfile.ZIP_STORED) as z:
        for fp, zip_rel in inputs:
            rel = str(zip_rel)
            info = zipfile.ZipInfo(filename=rel, date_time=_FIXED_ZIP_DT)
            info.compress_type = zipfile.ZIP_STORED
            # Fixed permissions (0644) for determinism.
            info.external_attr = (0o644 & 0xFFFF) << 16
            with fp.open("rb") as f:
                data = f.read()
            z.writestr(info, data)

    # Atomic replace.
    if out_zip.exists():
        out_zip.unlink()
    tmp_zip.replace(out_zip)


def export_game_export_bundle_v1(*, repo_root: Path, work_root: Path) -> Tuple[Path, Path]:
    stage = "MVP_READY"

    # Ensure the minimal game artifact surface exists (idempotent).
    from tools.game_artifact_index_export import export_game_artifact_index
    from tools.game_battle_replays_export import export_game_battle_replays
    from tools.game_economy_ledger_export import export_game_economy_ledger
    from tools.game_map_tiles_export import export_game_map_tiles
    from tools.game_world_snapshot_export import export_game_world_snapshot

    # v250: export additional MVP_READY artifacts first, then build index.
    export_game_world_snapshot(repo_root=repo_root, work_root=work_root, seed=1, ticks=5)
    export_game_battle_replays(repo_root=repo_root, work_root=work_root, seed=1)
    export_game_economy_ledger(repo_root=repo_root, work_root=work_root, seed=1)
    export_game_map_tiles(repo_root=repo_root, work_root=work_root, seed=1)
    export_game_artifact_index(repo_root=repo_root, work_root=work_root, seed=1)

    repo_files = _iter_repo_input_files(repo_root)
    inputs_hash = compute_game_export_inputs_hash(repo_root=repo_root)

    inputs: List[Tuple[Path, str]] = []
    for fp in repo_files:
        inputs.append((fp, fp.relative_to(repo_root).as_posix()))
    # v246: add work_root-produced index + artifacts.
    inputs.extend(_iter_work_artifacts(work_root=work_root))
    inputs = sorted(inputs, key=lambda t: str(t[1]))

    bundle_path = work_root / "exports" / "game_mvp_v1.zip"
    _write_deterministic_zip(repo_root=repo_root, inputs=inputs, out_zip=bundle_path)
    bundle_sha256 = _sha256_file(bundle_path) if bundle_path.is_file() else ""

    payload: Dict[str, Any] = {
        "schema": "game_export_bundle_v1",
        "ok": bool(bundle_sha256),
        "stage": stage,
        "bundle_path": (Path("exports") / "game_mvp_v1.zip").as_posix(),
        "bundle_sha256": str(bundle_sha256),
        "inputs_hash": str(inputs_hash),
        "generated_by": "tools/game_export_bundle_v1.py",
        "schema_version": 1,
    }

    report_path = work_root / "reports" / "game_export_bundle.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(canonical_dumps(payload), encoding="utf-8")
    return bundle_path, report_path


def main() -> int:
    import argparse

    p = argparse.ArgumentParser(description="Export deterministic game bundle (MVP) and report")
    p.add_argument("--work-root", required=True)
    args = p.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    work_root = Path(str(args.work_root))
    export_game_export_bundle_v1(repo_root=repo_root, work_root=work_root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
