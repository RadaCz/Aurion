import pytest

pytestmark = [pytest.mark.api, pytest.mark.studio]

import os, tempfile
from studio.machine import advance
from studio.api import export_run_bundle, latest_run

def test_latest_run_export_bundle_hash_stable():
    with tempfile.TemporaryDirectory() as d:
        advance(d, "o1", auto_payment=False)
        advance(d, "o1", auto_payment=True)
        r = latest_run(d, "o1", stage="FULL_READY")
        assert r is not None
        out1 = os.path.join(d, "a.zip")
        out2 = os.path.join(d, "b.zip")
        h1 = export_run_bundle(d, "o1", r["stage"], r["run_id"], out1)
        h2 = export_run_bundle(d, "o1", r["stage"], r["run_id"], out2)
        assert h1 == h2
