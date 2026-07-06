import json
import tempfile
from pathlib import Path

from studio.machine import advance_to_full
from tools.studio_trust_gate_proof import verify_studio_trust_gate_v2


def _read_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def _write_json(p: Path, obj) -> None:
    p.write_text(json.dumps(obj, sort_keys=True, indent=2), encoding="utf-8")


def test_studio_product_contract_v1_passes_and_detects_manifest_tamper() -> None:
    with tempfile.TemporaryDirectory() as d:
        work_root = Path(d)

        # Create an order + deliverable trust files using the standard machine flow.
        advance_to_full(str(work_root), "o_pc", auto_payment=True)

        proof = verify_studio_trust_gate_v2(work_root=work_root)
        assert proof.get("ok") is True, proof
        assert proof.get("product_contract_ok") is True, proof

        # Tamper manifest.product_id => contract must fail.
        manifest_path = work_root / "studio" / "out" / "demo" / "manifest.json"
        assert manifest_path.exists()
        manifest = _read_json(manifest_path)
        manifest["product_id"] = "p_tampered"
        _write_json(manifest_path, manifest)

        proof2 = verify_studio_trust_gate_v2(work_root=work_root)
        assert proof2.get("ok") is False, proof2
        assert proof2.get("reason") in (
            "product_id_mismatch",
            "template_id_mismatch",
            "catalog_sha256_mismatch",
            "limits_mismatch",
            "missing_order_record",
            "missing_order_id",
        ), proof2
