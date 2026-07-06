"""Studio health.json generator (MVP 1.0)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, Optional


def generate_studio_health(workdir: str, repo_root: Optional[Path] = None) -> Dict[str, Any]:
    """Generate studio/out/health.json.
    
    Args:
        workdir: Studio workdir
        repo_root: Repository root (default: resolve from this file)
    
    Returns:
        dict with health data
    """
    if repo_root is None:
        repo_root = Path(__file__).resolve().parents[2]
    
    health = {
        "schema": "studio_health_v1",
        "status": "ok",
    }
    
    # Check orders directory
    orders_dir = Path(workdir) / "orders"
    orders_count = 0
    if orders_dir.exists():
        orders_count = len([f for f in sorted(orders_dir.glob("*.json"), key=lambda p: p.as_posix()) if f.is_file()])
    health["orders_count"] = orders_count
    
    # Check outputs directory
    outputs_dir = Path(workdir) / "outputs"
    demo_count = 0
    full_count = 0
    if outputs_dir.exists():
        for order_dir in sorted(outputs_dir.iterdir(), key=lambda p: p.as_posix()):
            if order_dir.is_dir():
                if (order_dir / "demo.json").exists():
                    demo_count += 1
                if (order_dir / "full.json").exists():
                    full_count += 1
    health["demo_outputs_count"] = demo_count
    health["full_outputs_count"] = full_count
    
    # Check studio/out directory
    out_dir = repo_root / "studio" / "out"
    demo_zips = 0
    full_zips = 0
    if out_dir.exists():
        demo_dir = out_dir / "demo"
        full_dir = out_dir / "full"
        if demo_dir.exists():
            demo_zips = len([f for f in sorted(demo_dir.glob("*.zip"), key=lambda p: p.as_posix()) if f.is_file()])
        if full_dir.exists():
            full_zips = len([f for f in sorted(full_dir.glob("*.zip"), key=lambda p: p.as_posix()) if f.is_file()])
    health["demo_zips_count"] = demo_zips
    health["full_zips_count"] = full_zips
    
    return health


def write_studio_health(workdir: str, repo_root: Optional[Path] = None) -> Path:
    """Write studio/out/health.json.
    
    Returns:
        Path to health.json file
    """
    if repo_root is None:
        repo_root = Path(__file__).resolve().parents[2]
    
    health = generate_studio_health(workdir, repo_root)
    
    out_dir = repo_root / "studio" / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    health_path = out_dir / "health.json"
    
    from aurion_core.canonical_json import canonical_dumps
    health_path.write_text(canonical_dumps(health) + "\n", encoding="utf-8")
    
    return health_path


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("Usage: python -m studio.health <workdir> [repo_root]")
        sys.exit(1)
    
    workdir = sys.argv[1]
    repo_root = Path(sys.argv[2]) if len(sys.argv) >= 3 else None
    
    health_path = write_studio_health(workdir, repo_root)
    print(f"Studio health written to {health_path}")
