from __future__ import annotations

import json
import tempfile
import zipfile
from pathlib import Path

from studio.receipt_bundle_v1 import write_receipt_bundle_zip


def test_studio_receipt_bundle_contains_invoice_and_proof_v1() -> None:
    with tempfile.TemporaryDirectory() as d:
        wd = Path(d) / 'w'
        wd.mkdir(parents=True, exist_ok=True)
        (wd / 'orders').mkdir(parents=True, exist_ok=True)
        (wd / 'payments').mkdir(parents=True, exist_ok=True)
        (wd / 'studio' / 'out' / 'demo').mkdir(parents=True, exist_ok=True)

        oid = 'order_1'
        (wd / 'orders' / f'{oid}.json').write_text(json.dumps({'schema': 'order_v1', 'order_id': oid}, sort_keys=True) + '\n', encoding='utf-8')
        (wd / 'payments' / f'{oid}.json').write_text(json.dumps({'schema': 'payment_v1', 'order_id': oid}, sort_keys=True) + '\n', encoding='utf-8')

        out = write_receipt_bundle_zip(workdir=str(wd), order_id=oid)
        zp = Path(out)
        assert zp.exists()
        with zipfile.ZipFile(zp, 'r') as z:
            names = set(z.namelist())
            assert 'studio/invoice.json' in names
            assert 'ops/proof_hash.txt' in names
            assert 'studio/deliverable_placeholder.zip' in names
