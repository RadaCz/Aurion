import os, tempfile
from studio.machine import advance_to_full
from studio.api import latest_run, export_run_bundle
from studio.deliverables import list_deliverables

def test_manifest_records_on_export():
    with tempfile.TemporaryDirectory() as d:
        advance_to_full(d, "o1", auto_payment=True)
        r = latest_run(d, "o1", stage="FULL_READY")
        assert r is not None
        out_zip = os.path.join(d, "exports", "o1_full.zip")
        h = export_run_bundle(d, "o1", r["stage"], r["run_id"], out_zip)
        items = list_deliverables(d)
        assert len(items) >= 1
        assert items[-1]["sha256"] == h
