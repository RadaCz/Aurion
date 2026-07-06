from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from tools.validate_assets_manifest import validate_manifest

ALLOWED_CATEGORIES = {"buildings", "tiles", "events"}


def _repo_root() -> Path:
    # tools/sd/import_batch.py -> repo root is 2 parents up
    return Path(__file__).resolve().parents[2]


def _load_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _save_json(p: Path, obj: dict) -> None:
    p.write_text(json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description="Batch import curated A1111 PNGs and update assets/generated/manifest.json")
    ap.add_argument("--batch-json", default=str(Path(__file__).with_suffix(".json")), help="JSON mapping file (see template)")
    ap.add_argument("--version", type=int, default=1, help="asset version integer (v#) applied to all imports")
    args = ap.parse_args()

    batch_path = Path(args.batch_json).expanduser()
    if not batch_path.exists():
        raise SystemExit(f"FAIL: batch json not found: {batch_path}")

    root = _repo_root()
    gen = root / "assets" / "generated"
    manifest_path = gen / "manifest.json"
    if not manifest_path.exists():
        raise SystemExit(f"FAIL: manifest not found: {manifest_path}")

    m = _load_json(manifest_path)
    if m.get("schema") != "asset_manifest_v1":
        raise SystemExit("FAIL: invalid manifest schema")

    batch = _load_json(batch_path)
    if not isinstance(batch, dict):
        raise SystemExit("FAIL: batch json must be an object")

    ver = int(args.version)
    if ver <= 0:
        raise SystemExit("FAIL: --version must be > 0")

    for category, mapping in batch.items():
        if category not in ALLOWED_CATEGORIES:
            raise SystemExit(f"FAIL: unknown category: {category}")
        if not isinstance(mapping, dict):
            raise SystemExit(f"FAIL: batch.{category} must be an object")
        m.setdefault(category, {})
        if not isinstance(m.get(category), dict):
            raise SystemExit(f"FAIL: manifest.{category} must be dict")

        for key, src_path in mapping.items():
            if not isinstance(key, str) or not key.strip():
                raise SystemExit(f"FAIL: invalid key in {category}")
            if not isinstance(src_path, str) or not src_path.strip():
                raise SystemExit(f"FAIL: invalid src path for {category}.{key}")
            src = Path(src_path).expanduser().resolve()
            if not src.exists():
                raise SystemExit(f"FAIL: src not found for {category}.{key}: {src}")
            if src.suffix.lower() != ".png":
                raise SystemExit(f"FAIL: src must be .png for {category}.{key}: {src}")

            out_rel = f"{category}/{key}_v{ver}.png"
            out_path = gen / out_rel
            out_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, out_path)

            m[category][key] = {"file": out_rel}

    _save_json(manifest_path, m)

    # Hard validate SSOT
    validate_manifest(_load_json(manifest_path), repo_root=root)

    print("OK: batch import complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
