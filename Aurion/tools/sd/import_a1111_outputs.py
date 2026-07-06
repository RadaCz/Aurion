from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from PIL import Image


ALLOWED_CATEGORIES = {"buildings", "tiles", "events", "units_pixel", "siege_pixel", "fx_pixel"}


def _repo_root() -> Path:
    # tools/sd/import_a1111_outputs.py -> repo root is 2 parents up
    return Path(__file__).resolve().parents[2]


def _load_manifest(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _expected_px(manifest: dict, *, category: str) -> tuple[int, int] | None:
    meta = manifest.get("meta") if isinstance(manifest.get("meta"), dict) else None
    cats = meta.get("categories") if isinstance(meta.get("categories"), dict) else None
    cc = cats.get(category) if isinstance(cats.get(category), dict) else None
    px = cc.get("px") if cc is not None else None
    if not isinstance(px, list) or len(px) != 2:
        return None
    w = int(px[0])
    h = int(px[1])
    if w <= 0 or h <= 0:
        return None
    return (w, h)


def _category_pivot(manifest: dict, *, category: str) -> tuple[int, int] | None:
    meta = manifest.get("meta") if isinstance(manifest.get("meta"), dict) else None
    cats = meta.get("categories") if isinstance(meta.get("categories"), dict) else None
    cc = cats.get(category) if isinstance(cats.get(category), dict) else None
    pv = cc.get("pivot") if cc is not None else None
    if not isinstance(pv, list) or len(pv) != 2:
        return None
    x = int(pv[0])
    y = int(pv[1])
    if x < 0 or y < 0:
        return None
    return (x, y)


def _require_png_size(src: Path, *, expected: tuple[int, int]) -> None:
    with Image.open(src) as im:
        sz = im.size
        # Pixel-perfect pipeline requires true RGBA to avoid palette/alpha surprises.
        mode = str(im.mode or "")
        if mode != "RGBA":
            raise SystemExit(f"FAIL: src png mode {mode} != RGBA (pixel pipeline requires RGBA)")
    if tuple(sz) != tuple(expected):
        raise SystemExit(f"FAIL: src png size {sz} != expected {expected} for category")


def _save_manifest(p: Path, obj: dict) -> None:
    p.write_text(json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description="Import a curated A1111 PNG into assets/generated and update manifest.json")
    ap.add_argument("--category", required=True, choices=sorted(ALLOWED_CATEGORIES))
    ap.add_argument("--key", required=True, help="asset key, e.g. lumberyard")
    ap.add_argument("--src", required=True, help="path to source PNG")
    ap.add_argument("--version", type=int, default=1, help="asset version integer (v#)")
    args = ap.parse_args()

    category = str(args.category)
    key = str(args.key).strip()
    if not key:
        raise SystemExit("FAIL: --key is empty")

    src = Path(args.src).expanduser().resolve()
    if not src.exists():
        raise SystemExit(f"FAIL: src not found: {src}")
    if src.suffix.lower() != ".png":
        raise SystemExit("FAIL: src must be a .png")

    root = _repo_root()
    gen = root / "assets" / "generated"
    manifest_path = gen / "manifest.json"
    if not manifest_path.exists():
        raise SystemExit(f"FAIL: manifest not found: {manifest_path}")

    m = _load_manifest(manifest_path)
    if m.get("schema") != "asset_manifest_v1":
        raise SystemExit("FAIL: invalid manifest schema")

    exp = _expected_px(m, category=category)
    if exp is not None:
        _require_png_size(src, expected=exp)

    pv = _category_pivot(m, category=category)
    if pv is None and exp is not None:
        raise SystemExit(f"FAIL: manifest.meta.categories.{category}.pivot missing")

    out_rel = f"{category}/{key}_v{int(args.version)}.png"
    out_path = gen / out_rel
    out_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, out_path)

    # Update SSOT
    m.setdefault(category, {})
    if not isinstance(m.get(category), dict):
        raise SystemExit(f"FAIL: manifest.{category} must be dict")
    entry = {"file": out_rel}
    if pv is not None:
        entry["pivot"] = [int(pv[0]), int(pv[1])]
    m[category][key] = entry

    _save_manifest(manifest_path, m)

    # Validate manifest using the repo tool (hard fail)
    from tools.validate_assets_manifest import validate_manifest

    # Hard validate SSOT (dict-based)
    validate_manifest(_load_manifest(manifest_path), repo_root=root)

    print(f"OK: imported {src.name} -> {out_rel}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
