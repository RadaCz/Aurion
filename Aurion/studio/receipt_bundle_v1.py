from __future__ import annotations

import hashlib
import os
import zipfile
from pathlib import Path
from typing import Dict, List, Tuple

from aurion_core.canonical_json import canonical_dumps


_FIXED_ZIP_DT = (2020, 1, 1, 0, 0, 0)




def _sha256_bytes(data: bytes) -> str:
    h = hashlib.sha256()
    h.update(data)
    return h.hexdigest()


def _sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        while True:
            b = f.read(1024 * 1024)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def write_receipt_bundle_zip(*, workdir: str, order_id: str, out_rel: str = "exports/receipt_bundle.zip") -> str:
    """Create a deterministic receipt/deliverable bundle for Studio.

    Bundle contents (if present) + generated artifacts:
      - studio/invoice.json (generated)
      - ops/proof_hash.txt (generated)
      - studio/deliverable_placeholder.zip (generated)

    Bundle contents (if present):
      - studio/out/demo/manifest.json
      - studio/out/demo/receipt.json
      - orders/<order_id>.json
      - payments/<order_id>.json

    The zip contains a deterministic manifest (ops/receipt_bundle_manifest.json) with sha256 of each file.
    """

    wd = Path(workdir)
    oid = str(order_id)
    if not oid:
        raise AssertionError("STUDIO_RECEIPT_BUNDLE_EMPTY_ORDER_ID")

    out_path = wd / str(out_rel)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    files: List[Tuple[str, Path]] = []
    candidates = [
        ("studio/out/demo/manifest.json", wd / "studio" / "out" / "demo" / "manifest.json"),
        ("studio/out/demo/receipt.json", wd / "studio" / "out" / "demo" / "receipt.json"),
        (f"orders/{oid}.json", wd / "orders" / f"{oid}.json"),
        (f"payments/{oid}.json", wd / "payments" / f"{oid}.json"),
    ]
    for arc, p in candidates:
        if p.exists() and p.is_file():
            files.append((str(arc), p))

    files_sorted = sorted(files, key=lambda it: it[0])
    manifest_files: List[Dict[str, str]] = []
    for arc, p in files_sorted:
        manifest_files.append({"path": str(arc), "sha256": _sha256_file(p)})

    manifest = {
        "schema": "studio_receipt_bundle_manifest_v1",
        "order_id": oid,
        "files": manifest_files,
    }
    mbytes = (canonical_dumps(manifest) + "\n").encode("utf-8")

    # Generated artifacts (deterministic).
    invoice = {
        "schema": "studio_invoice_v1",
        "order_id": oid,
        "currency": "USD",
        "amount_cents": int(os.environ.get("AURION_STUDIO_INVOICE_AMOUNT_CENTS", "0") or 0),
        "status": "UNPAID",
    }
    invoice_bytes = (canonical_dumps(invoice) + "\n").encode("utf-8")

    # Deliverable placeholder zip (deterministic fixed timestamps).
    import zipfile as _zf
    from io import BytesIO
    bio = BytesIO()
    with _zf.ZipFile(bio, mode="w", compression=_zf.ZIP_DEFLATED, compresslevel=9) as zz:
        zi = _zf.ZipInfo("README.txt", date_time=_FIXED_ZIP_DT)
        zi.compress_type = _zf.ZIP_DEFLATED
        zi.external_attr = (0o644 & 0xFFFF) << 16
        zz.writestr(zi, b"Deliverables placeholder.\n")
    deliverable_bytes = bio.getvalue()

    # Proof hash: sha256 of receipt bundle manifest JSON bytes.
    proof_hash = _sha256_bytes(mbytes)
    proof_bytes = (proof_hash + "\n").encode("utf-8")


    tmp = out_path.with_suffix(out_path.suffix + ".tmp")
    if tmp.exists():
        try:
            tmp.unlink()
        except OSError:
            pass

    with zipfile.ZipFile(str(tmp), mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        info0 = zipfile.ZipInfo(filename="ops/receipt_bundle_manifest.json", date_time=_FIXED_ZIP_DT)
        info0.compress_type = zipfile.ZIP_DEFLATED
        info0.external_attr = (0o644 & 0xFFFF) << 16
        z.writestr(info0, mbytes)

        info_inv = zipfile.ZipInfo(filename="studio/invoice.json", date_time=_FIXED_ZIP_DT)
        info_inv.compress_type = zipfile.ZIP_DEFLATED
        info_inv.external_attr = (0o644 & 0xFFFF) << 16
        z.writestr(info_inv, invoice_bytes)

        info_pf = zipfile.ZipInfo(filename="ops/proof_hash.txt", date_time=_FIXED_ZIP_DT)
        info_pf.compress_type = zipfile.ZIP_DEFLATED
        info_pf.external_attr = (0o644 & 0xFFFF) << 16
        z.writestr(info_pf, proof_bytes)

        info_del = zipfile.ZipInfo(filename="studio/deliverable_placeholder.zip", date_time=_FIXED_ZIP_DT)
        info_del.compress_type = zipfile.ZIP_DEFLATED
        info_del.external_attr = (0o644 & 0xFFFF) << 16
        z.writestr(info_del, deliverable_bytes)

        for arc, p in files_sorted:
            info = zipfile.ZipInfo(filename=str(arc), date_time=_FIXED_ZIP_DT)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o644 & 0xFFFF) << 16
            z.writestr(info, p.read_bytes())

    if out_path.exists():
        out_path.unlink()
    tmp.replace(out_path)
    return str(out_path)
