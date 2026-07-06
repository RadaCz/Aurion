"""README.md generator for Studio demo.zip and full.zip bundles (MVP 1.0)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional


def generate_readme(
    *,
    order_id: str,
    stage: str,
    run_id: str,
    order_data: Optional[Dict[str, Any]] = None,
    demo_data: Optional[Dict[str, Any]] = None,
    full_data: Optional[Dict[str, Any]] = None,
) -> str:
    """Generate README.md content for Studio bundle.
    
    Args:
        order_id: Order ID
        stage: Stage (DEMO_READY or FULL_READY)
        run_id: Run ID
        order_data: Order JSON data (optional)
        demo_data: Demo output JSON data (optional)
        full_data: Full output JSON data (optional)
    
    Returns:
        README.md content as string (deterministic, no timestamps)
    """
    lines = []
    lines.append("# Studio Deliverable")
    lines.append("")
    lines.append(f"**Order ID:** `{order_id}`")
    lines.append(f"**Stage:** `{stage}`")
    lines.append(f"**Run ID:** `{run_id}`")
    lines.append("")
    
    if order_data:
        template_id = order_data.get("template_id", "unknown")
        lines.append(f"**Template:** `{template_id}`")
        lines.append("")
    
    lines.append("## Contents")
    lines.append("")
    lines.append("- `contract.json` - Contract definition")
    lines.append("- `proof.json` - Proof of execution")
    lines.append("- `run/meta.json` - Run metadata")
    lines.append("- `run/proof.json` - Run proof")
    lines.append("- `workdir/orders/{order_id}.json` - Order definition")
    lines.append("")
    
    if demo_data:
        lines.append("## Demo Output")
        lines.append("")
        lines.append("Demo output is available in `workdir/outputs/{order_id}/demo.json`")
        lines.append("")
    
    if full_data:
        lines.append("## Full Output")
        lines.append("")
        lines.append("Full output is available in `workdir/outputs/{order_id}/full.json`")
        lines.append("")
        lines.append("Generated project scaffold is in `workdir/outputs/{order_id}/project/`")
        lines.append("")
    
    lines.append("## Verification")
    lines.append("")
    lines.append("All artifacts are deterministic and can be verified using:")
    lines.append("- SHA256 hashes in deliverable manifest")
    lines.append("- Canonical JSON format (sorted keys)")
    lines.append("- Fixed ZIP timestamps (1980-01-01)")
    lines.append("")
    
    return "\n".join(lines)


def write_readme_to_bundle(
    *,
    workdir: str,
    order_id: str,
    stage: str,
    run_id: str,
    bundle_path: str,
) -> None:
    """Write README.md to existing ZIP bundle.
    
    Args:
        workdir: Studio workdir
        order_id: Order ID
        stage: Stage
        run_id: Run ID
        bundle_path: Path to ZIP bundle
    """
    import zipfile
    import tempfile
    
    # Load order data
    order_path = Path(workdir) / "orders" / f"{order_id}.json"
    order_data = None
    if order_path.exists():
        try:
            with open(order_path, "r", encoding="utf-8-sig") as f:
                order_data = json.load(f)
        except (OSError, json.JSONDecodeError, ValueError, TypeError):
            pass
    
    # Load demo/full data
    demo_data = None
    full_data = None
    demo_path = Path(workdir) / "outputs" / order_id / "demo.json"
    full_path = Path(workdir) / "outputs" / order_id / "full.json"
    
    if demo_path.exists():
        try:
            with open(demo_path, "r", encoding="utf-8-sig") as f:
                demo_data = json.load(f)
        except (OSError, json.JSONDecodeError, ValueError, TypeError):
            pass
    
    if full_path.exists():
        try:
            with open(full_path, "r", encoding="utf-8-sig") as f:
                full_data = json.load(f)
        except (OSError, json.JSONDecodeError, ValueError, TypeError):
            pass
    
    # Generate README
    readme_content = generate_readme(
        order_id=order_id,
        stage=stage,
        run_id=run_id,
        order_data=order_data,
        demo_data=demo_data,
        full_data=full_data,
    )
    
    # Add README to ZIP
    with zipfile.ZipFile(bundle_path, "a", compression=zipfile.ZIP_DEFLATED) as zf:
        # Use fixed timestamp (1980-01-01) for determinism
        zi = zipfile.ZipInfo("README.md", date_time=(1980, 1, 1, 0, 0, 0))
        zf.writestr(zi, readme_content.encode("utf-8"))


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 5:
        print("Usage: python -m studio.tools.readme_generator <workdir> <order_id> <stage> <run_id> <bundle_path>")
        sys.exit(1)
    
    write_readme_to_bundle(
        workdir=sys.argv[1],
        order_id=sys.argv[2],
        stage=sys.argv[3],
        run_id=sys.argv[4],
        bundle_path=sys.argv[5],
    )
    print(f"README.md added to {sys.argv[5]}")
