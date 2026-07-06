#!/usr/bin/env python3
"""
Import SD run outputs into assets/generated/manifest.json.

Reads meta.json from sd_runs/<category>/<run_id>/ and imports images
into assets/generated/<category>/<key>_vN.png with version bumping.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any, Dict

try:
    from tools.validate_assets_manifest import validate_manifest
except ImportError:
    validate_manifest = None


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _load_json(p: Path) -> Dict[str, Any]:
    return json.loads(p.read_text(encoding="utf-8"))


def _save_json(p: Path, obj: Dict[str, Any]) -> None:
    p.write_text(json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def _sha256_file(path: Path) -> str:
    """Calculate SHA256 hash of file."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(8192):
            h.update(chunk)
    return h.hexdigest()


def _get_next_version(manifest: Dict[str, Any], category: str, key: str) -> int:
    """Get next version number for asset (current + 1, or 1 if new)."""
    cat_data = manifest.get(category, {})
    if not isinstance(cat_data, dict):
        return 1
    
    asset_data = cat_data.get(key, {})
    if not isinstance(asset_data, dict):
        return 1
    
    file_path = asset_data.get("file", "")
    if not file_path:
        return 1
    
    # Extract version from filename: key_vN.png
    try:
        parts = Path(file_path).stem.split("_v")
        if len(parts) == 2:
            return int(parts[1]) + 1
    except (ValueError, IndexError):
        pass
    
    return 1


def main() -> int:
    ap = argparse.ArgumentParser(description="Import SD run into assets/generated")
    ap.add_argument("--run-id", required=True, help="Run ID (e.g., nightly_001)")
    ap.add_argument("--input", default="sd_runs", help="Input directory root (default: sd_runs)")
    ap.add_argument("--assets-dir", default="assets/generated", help="Assets directory (default: assets/generated)")
    ap.add_argument("--version-mode", default="bump", choices=["bump", "manual"], help="Version mode: bump (auto) or manual")
    ap.add_argument("--dry-run", action="store_true", help="Dry run: show what would be imported without actually doing it")
    args = ap.parse_args()

    repo_root = _repo_root()
    input_root = (repo_root / args.input).expanduser()
    assets_dir = repo_root / args.assets_dir
    manifest_path = assets_dir / "manifest.json"
    run_id = args.run_id

    if not manifest_path.exists():
        raise SystemExit(f"FAIL: manifest not found: {manifest_path}")

    manifest = _load_json(manifest_path)
    if manifest.get("schema") != "asset_manifest_v1":
        raise SystemExit("FAIL: invalid manifest schema")

    # Find all meta.json files for this run_id
    meta_files = sorted(input_root.glob(f"*/{run_id}/meta.json"), key=lambda p: p.as_posix())
    if not meta_files:
        raise SystemExit(f"FAIL: No meta.json files found for run_id: {run_id}")

    imported = []
    skipped = []

    for meta_path in meta_files:
        category = meta_path.parent.parent.name
        run_dir = meta_path.parent
        
        # Load meta.json
        try:
            meta = _load_json(meta_path)
        except (OSError, ValueError, UnicodeDecodeError, KeyError) as e:
            print(f"[SKIP] {category}: Failed to load meta.json: {e}")
            skipped.append((category, None, str(e)))
            continue

        if meta.get("status") != "ok":
            print(f"[SKIP] {category}: Status is not 'ok': {meta.get('status')}")
            skipped.append((category, None, f"status={meta.get('status')}"))
            continue

        # Map category to assets directory structure
        category_map = {
            "icons_pixel": "icons",
            "items_pixel": "icons/items",
            "skill_icons_pixel": "icons/skills",
            "props_pixel": "props",
            "resource_nodes_pixel": "resource_nodes",
            "units_pixel": "sprites/units",
            "monsters_pixel": "sprites/monsters",
            "tiles_pixel": "tiles",
            "buildings": "buildings",
            "portraits": "portraits",
            "dungeon_backgrounds": "backgrounds/dungeon",
            "ui_panels": "ui",
        }
        
        # Use mapped category name for assets directory, but keep original for manifest
        assets_category = category_map.get(category, category)
        
        # Check if category exists in manifest (or create it)
        if category not in manifest:
            manifest[category] = {}

        if not isinstance(manifest.get(category), dict):
            raise SystemExit(f"FAIL: manifest.{category} must be dict")

        # Process seeds (each seed entry can have variants)
        seeds = meta.get("seeds", [])
        images_list = meta.get("images", [])
        
        # Build mapping: key -> first variant image path (v00 or first if no variants)
        # Strategy: scan all images and match by key pattern, prefer v00, skip rejected
        key_to_image = {}
        
        # First, build a set of rejected variant seeds for quick lookup
        rejected_variants = set()
        for seed_data in seeds:
            key = seed_data.get("key")
            if not key:
                continue
            variant_seeds = seed_data.get("seeds", [])
            for variant_seed in variant_seeds:
                if variant_seed.get("status") == "rejected":
                    variant_idx = variant_seed.get("variant", -1)
                    rejected_variants.add((key, variant_idx))
        
        for img_rel in images_list:
            # Skip raw files
            if "__raw" in img_rel:
                continue
            
            # Skip rejected files (by filename pattern)
            if "__REJECT_" in img_rel or "/rejects/" in img_rel:
                continue
            
            # Extract key and variant from filename: category__key__vXX__s...
            # Find key by matching against seeds
            for seed_data in seeds:
                key = seed_data.get("key")
                if not key:
                    continue
                
                # Check if this image belongs to this key
                key_pattern = f"__{key}__"
                if key_pattern in img_rel:
                    # Extract variant index from filename
                    variant_idx = -1
                    if "__v" in img_rel:
                        try:
                            parts = img_rel.split("__v")
                            if len(parts) >= 2:
                                variant_part = parts[1].split("__")[0]
                                variant_idx = int(variant_part)
                        except (ValueError, IndexError):
                            pass
                    
                    # Skip if this variant is rejected
                    if (key, variant_idx) in rejected_variants:
                        continue
                    
                    # Check if we already have a better variant (v00 preferred)
                    if key not in key_to_image:
                        key_to_image[key] = input_root / img_rel
                    elif "__v00__" in img_rel:
                        # Prefer v00 variant
                        key_to_image[key] = input_root / img_rel
                    # If we already have v00, don't replace it

        # Import each key
        for key, src_path in key_to_image.items():
            if not src_path.exists():
                print(f"[SKIP] {category}/{key}: Source image not found: {src_path}")
                skipped.append((category, key, "source not found"))
                continue

            # Skip raw files (use downscaled version)
            if "__raw" in src_path.name:
                continue

            # Get next version
            if args.version_mode == "bump":
                version = _get_next_version(manifest, category, key)
            else:
                # Manual mode would require --version flag per key, skip for now
                version = 1

            # Use mapped category for directory structure
            # Stable naming: {key}__v{variant:02d}_v{version}.png (without seed, with variant)
            # Extract variant from filename if present (e.g., __v00__)
            variant_suffix = ""
            if "__v" in src_path.stem and "__s" in src_path.stem:
                # Pattern: category__key__v00__s12345 -> extract v00
                parts = src_path.stem.split("__v")
                if len(parts) >= 2:
                    variant_part = parts[1].split("__")[0]
                    try:
                        variant_num = int(variant_part)
                        variant_suffix = f"__v{variant_num:02d}"
                    except ValueError:
                        pass
            
            out_rel = f"{assets_category}/{key}{variant_suffix}_v{version}.png"
            out_path = assets_dir / out_rel

            if args.dry_run:
                print(f"[DRY-RUN] Would import: {src_path.name} -> {out_rel} (v{version})")
                imported.append((category, key, out_rel, version))
                continue

            # Copy file
            out_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_path, out_path)

            # Update manifest (use original category name, but file path uses mapped category)
            manifest[category][key] = {"file": out_rel}

            print(f"[OK] {category}/{key}: {src_path.name} -> {out_rel} (v{version})")
            imported.append((category, key, out_rel, version))

    # Save manifest
    if not args.dry_run and imported:
        _save_json(manifest_path, manifest)
        
        # Validate manifest
        if validate_manifest:
            try:
                validate_manifest(_load_json(manifest_path), repo_root=repo_root)
            except (OSError, ValueError, UnicodeDecodeError, KeyError) as e:
                print(f"[WARN] Manifest validation failed: {e}")

    # Summary
    print(f"\n[SUMMARY] Run ID: {run_id}")
    print(f"  Imported: {len(imported)} assets")
    for cat, key, rel, ver in imported:
        print(f"    {cat}/{key} -> {rel} (v{ver})")
    if skipped:
        print(f"  Skipped: {len(skipped)}")
        for cat, key, reason in skipped[:10]:  # Limit output
            print(f"    {cat}/{key or 'N/A'}: {reason}")

    return 0 if imported else 1


if __name__ == "__main__":
    raise SystemExit(main())
