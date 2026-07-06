from __future__ import annotations

import json
import zipfile
from pathlib import Path

from studio.intake import create_order, confirm_payment
from studio.order_lifecycle import reproduce_latest_deliverable, mark_stage
from studio.receipt_bundle_v1 import write_receipt_bundle_zip


def test_studio_order_flow_produces_receipt_bundle_v1(tmp_path: Path) -> None:
    workdir = str(tmp_path)
    oid = "order_demo_1"

    # 1) Create order deterministically.
    create_order(workdir, oid, demo_template="python_cli", full_template="python_cli", options={"kind": "demo"}, overwrite=True)
    mark_stage(workdir=workdir, order_id=oid, stage="CREATED")

    # 2) Confirm payment (adapter stub).
    confirm_payment(workdir, oid, provider="stub", amount="0", currency="USD", overwrite=True)
    mark_stage(workdir=workdir, order_id=oid, stage="PAID")

    # 3) Materialize demo trust files (manifest + receipt).
    out = reproduce_latest_deliverable(workdir=workdir, order_id=oid, seed=0)
    assert out.get("ok") is True
    assert (tmp_path / "studio" / "out" / "demo" / "manifest.json").is_file()
    assert (tmp_path / "studio" / "out" / "demo" / "receipt.json").is_file()

    # 4) Build a deterministic receipt bundle.
    zpath = Path(write_receipt_bundle_zip(workdir=workdir, order_id=oid, out_rel="exports/receipt_bundle.zip"))
    assert zpath.is_file()

    with zipfile.ZipFile(str(zpath), "r") as z:
        names = sorted(z.namelist())
        assert "ops/receipt_bundle_manifest.json" in names
        assert "studio/out/demo/manifest.json" in names
        assert "studio/out/demo/receipt.json" in names
        assert f"orders/{oid}.json" in names
        assert f"payments/{oid}.json" in names
        m = json.loads(z.read("ops/receipt_bundle_manifest.json").decode("utf-8"))
        assert m.get("schema") == "studio_receipt_bundle_manifest_v1"
        assert m.get("order_id") == oid
