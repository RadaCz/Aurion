from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, Tuple

from PIL import Image


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _load_json(p: Path) -> Dict[str, Any]:
    return json.loads(p.read_text(encoding="utf-8"))


def _expected_px(manifest: Dict[str, Any], *, category: str) -> Tuple[int, int] | None:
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


def _category_pivot(manifest: Dict[str, Any], *, category: str) -> Tuple[int, int] | None:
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


def _img_info(p: Path) -> Tuple[Tuple[int, int], str]:
    with Image.open(p) as im:
        return (tuple(im.size), str(im.mode))


def _fail(msg: str) -> int:
    print(f"FAIL: {msg}")
    return 2


def main(argv: list[str] | None = None) -> int:
    _ = argv or sys.argv[1:]
    root = _repo_root()
    manifest_path = root / "assets" / "generated" / "manifest.json"
    if not manifest_path.exists():
        return _fail("assets/generated/manifest.json not found")
    try:
        manifest = _load_json(manifest_path)
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return _fail("manifest.json unreadable")
    if manifest.get("schema") != "asset_manifest_v1":
        return _fail("invalid schema")
    base = root / "assets" / "generated"

    for category in ("tiles", "buildings", "events", "units_pixel", "siege_pixel", "fx_pixel"):
        exp = _expected_px(manifest, category=category)
        if exp is None:
            continue
        pv_cat = _category_pivot(manifest, category=category)
        if pv_cat is None:
            return _fail(f"meta.categories.{category}.pivot missing")
        sec = manifest.get(category)
        if not isinstance(sec, dict):
            continue
        for k, entry in sec.items():
            if not isinstance(entry, dict):
                return _fail(f"{category}.{k} entry must be dict")
            pv = entry.get("pivot")
            if pv is None:
                pv_xy = pv_cat
            else:
                if not isinstance(pv, list) or len(pv) != 2:
                    return _fail(f"{category}.{k} pivot must be [x,y]")
                try:
                    pv_xy = (int(pv[0]), int(pv[1]))
                except (ValueError, TypeError):
                    return _fail(f"{category}.{k} pivot not int")
            if pv_xy[0] < 0 or pv_xy[1] < 0:
                return _fail(f"{category}.{k} pivot negative")
            # Bounds check against expected category size.
            if pv_xy[0] >= exp[0] or pv_xy[1] >= exp[1]:
                return _fail(f"{category}.{k} pivot out of bounds for {exp}")
            rel = str(entry.get("file") or "")
            if not rel:
                return _fail(f"{category}.{k} missing file")
            fpath = base / rel
            if not fpath.exists():
                # Existence is allowed to drift during SD runs.
                continue
            (sz, mode) = _img_info(fpath)
            if tuple(sz) != tuple(exp):
                return _fail(f"{category}.{k} size {sz} != expected {exp} ({rel})")
            if mode != "RGBA":
                return _fail(f"{category}.{k} image mode {mode} != RGBA ({rel})")

    print("OK: assets manifest pixel sizes valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
