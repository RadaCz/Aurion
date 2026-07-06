import os, tempfile, json
from studio.machine import advance

def test_machine_creates_run_records():
    with tempfile.TemporaryDirectory() as d:
        m1 = advance(d, "o1", auto_payment=False)
        assert m1["stage"] in ("PAYMENT_REQUIRED", "NOOP", "FULL_READY")
        # run directory exists
        rdir = os.path.join(d, "runs", "orders", "o1", m1["stage"], m1["run_id"])
        assert os.path.exists(os.path.join(rdir, "proof.json"))
        assert os.path.exists(os.path.join(rdir, "meta.json"))

        # advance with auto payment to reach full
        m2 = advance(d, "o1", auto_payment=True)
        rdir2 = os.path.join(d, "runs", "orders", "o1", m2["stage"], m2["run_id"])
        assert os.path.exists(os.path.join(rdir2, "proof.json"))
