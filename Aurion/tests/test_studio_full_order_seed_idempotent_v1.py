from __future__ import annotations

from pathlib import Path


def test_studio_full_order_seed_idempotent_v1(tmp_path: Path) -> None:
    """Seed routine must be idempotent and deterministic.

    This is the foundation for making Studio FULL order proofs reproducible in a clean work_root
    without manual steps.
    """

    repo_root = Path(__file__).resolve().parents[1]
    work_root = tmp_path / "work"

    from tools.studio_full_order_seed import ensure_studio_full_order_seed

    order_id_1, zip_path_1, zip_sha_1 = ensure_studio_full_order_seed(
        repo_root=repo_root,
        work_root=work_root,
        seed=1,
        order_key="studio_commerce_proof",
    )

    # Capture bytes of key artifacts.
    order_path = work_root / "orders" / f"{order_id_1}.json"
    payment_path = work_root / "payments" / f"{order_id_1}.json"
    manifest_path = work_root / "studio" / "out" / "demo" / "manifest.json"
    receipt_path = work_root / "studio" / "out" / "demo" / "receipt.json"

    b_order_1 = order_path.read_bytes()
    b_payment_1 = payment_path.read_bytes()
    b_manifest_1 = manifest_path.read_bytes()
    b_receipt_1 = receipt_path.read_bytes()
    b_zip_1 = zip_path_1.read_bytes()

    order_id_2, zip_path_2, zip_sha_2 = ensure_studio_full_order_seed(
        repo_root=repo_root,
        work_root=work_root,
        seed=1,
        order_key="studio_commerce_proof",
    )

    assert order_id_2 == order_id_1
    assert zip_sha_2 == zip_sha_1
    assert zip_path_2.read_bytes() == b_zip_1
    assert order_path.read_bytes() == b_order_1
    assert payment_path.read_bytes() == b_payment_1
    assert manifest_path.read_bytes() == b_manifest_1
    assert receipt_path.read_bytes() == b_receipt_1
