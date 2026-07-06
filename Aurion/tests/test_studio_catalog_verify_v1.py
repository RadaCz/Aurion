from __future__ import annotations

import json
import tempfile
from pathlib import Path

from tools.studio_catalog_verify import export_studio_catalog_verify


def test_studio_catalog_verify_v1_report_ok_and_schema() -> None:
    repo_root = Path(__file__).resolve().parents[1]

    with tempfile.TemporaryDirectory() as d:
        work_root = Path(d) / "work"
        export_studio_catalog_verify(repo_root=repo_root, work_root=work_root)

        report_path = work_root / "reports" / "studio_catalog_verify.json"
        assert report_path.exists()
        rep = json.loads(report_path.read_text(encoding="utf-8"))

        assert rep.get("schema") == "studio_catalog_verify_v1"
        assert rep.get("ok") is True
        assert isinstance(rep.get("errors"), list)
        assert rep.get("product_count", 0) >= 1

        # Minimal schema smoke: the exported products match the required fields.
        products = rep.get("products")
        assert isinstance(products, list) and products
        required = {
            "id",
            "name",
            "description",
            "price_demo",
            "price_full",
            "allowed_templates",
            "max_outputs",
            "required_entitlements",
        }
        for p in products:
            assert isinstance(p, dict)
            assert required.issubset(set(p.keys()))
