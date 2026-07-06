from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Tuple

from aurion_core.canonical_json import canonical_dumps, canonical_hash


_FIXED_ZIP_DT = (2020, 1, 1, 0, 0, 0)


def _sha256_bytes(b: bytes) -> str:
    h = hashlib.sha256()
    h.update(b)
    return h.hexdigest()


def _sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _read_json(p: Path, default: Any) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return default


def _write_text(p: Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def _collect_truth_hashes(workdir: str) -> Dict[str, str]:
    wd = Path(workdir)
    truth_files = ["world.json", "players.json", "villages.json", "map.json", "season_state.json", "season_ruleset.json"]
    out: Dict[str, str] = {}
    for fn in truth_files:
        p = wd / fn
        if not p.exists():
            continue
        doc = _read_json(p, None)
        if doc is None:
            continue
        out[fn] = canonical_hash(doc)
    return out


def write_proof_bundle_zip(workdir: str, *, out_dir: str, ops_dir: str) -> str:
    """Write deterministic proof_bundle.zip for season end from game-local code.

    Deterministic contents:
      - out/season_summary.json
      - out/leaderboard.json
      - out/dominance_metrics.json
      - ops/season_proof.json (truth hashes)

    Returns path to the zip.
    """
    wd = Path(workdir)
    outp = Path(out_dir)
    opsp = Path(ops_dir)
    outp.mkdir(parents=True, exist_ok=True)
    opsp.mkdir(parents=True, exist_ok=True)

    proof = {
        "schema": "season_proof_v1",
        "truth_hashes": _collect_truth_hashes(workdir),
    }
    proof_path = opsp / "season_proof.json"
    _write_text(proof_path, canonical_dumps(proof) + "\n")

    zip_path = opsp / "proof_bundle.zip"
    files: List[Tuple[str, Path]] = []
    for rel in [
        ("out/season_summary.json", outp / "season_summary.json"),
        ("out/leaderboard.json", outp / "leaderboard.json"),
        ("out/dominance_metrics.json", outp / "dominance_metrics.json"),
        ("ops/season_proof.json", proof_path),
    ]:
        arc, p = rel
        if p.exists():
            files.append((arc, p))

    files_sorted = sorted(files, key=lambda it: str(it[0]))

    # Deterministic manifest inside the bundle.
    manifest_files: List[Dict[str, str]] = []
    for arc, p in files_sorted:
        manifest_files.append({"path": str(arc), "sha256": _sha256_file(p)})
    manifest = {
        "schema": "season_export_bundle_manifest_v1",
        "workdir": str(Path(workdir).name),
        "files": manifest_files,
        "truth_hashes": _collect_truth_hashes(workdir),
        "manifest_sha256": "",
    }
    mbytes = (canonical_dumps(manifest) + "\n").encode("utf-8")
    manifest["manifest_sha256"] = _sha256_bytes(mbytes)
    mbytes = (canonical_dumps(manifest) + "\n").encode("utf-8")

    tmp_zip = zip_path.with_suffix(zip_path.suffix + ".tmp")
    tmp_unlink_error = None
    if tmp_zip.exists():
        try:
            tmp_zip.unlink()
        except OSError as e:
            tmp_unlink_error = e
    if tmp_unlink_error is not None and tmp_zip.exists():
        raise tmp_unlink_error

    with zipfile.ZipFile(str(tmp_zip), mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        # First write manifest (stable position).
        info0 = zipfile.ZipInfo(filename="ops/season_bundle_manifest.json", date_time=_FIXED_ZIP_DT)
        info0.compress_type = zipfile.ZIP_DEFLATED
        info0.external_attr = (0o644 & 0xFFFF) << 16
        z.writestr(info0, mbytes)

        for arc, p in files_sorted:
            rel = str(arc)
            info = zipfile.ZipInfo(filename=rel, date_time=_FIXED_ZIP_DT)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o644 & 0xFFFF) << 16
            with p.open("rb") as f:
                data = f.read()
            z.writestr(info, data)

    if zip_path.exists():
        zip_path.unlink()
    tmp_zip.replace(zip_path)

    return str(zip_path)
