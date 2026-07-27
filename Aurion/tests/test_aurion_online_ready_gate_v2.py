"""BLOK 2 gate: the v2 ready gate's local dry run proves single-domain truth.

Boots Game + Studio + the local reverse proxy (public mode) and runs smoke_v2
through ONE port — the real online model, no VPS. Marked slow_io/e2e because it
starts real servers.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

# heavy_io: boots a full local stack and probes many endpoints over HTTP; pin to the heavy_io worker so a
# single endpoint probe doesn't hit a transient connection failure racing other browsers (game_export_proof
# came back st=0 under `-n auto`; the whole smoke passes in zero-contention isolation).
pytestmark = [pytest.mark.gate, pytest.mark.e2e, pytest.mark.slow_io, pytest.mark.xdist_group(name="heavy_io")]


def test_local_dryrun_smoke_is_online_truth_pass() -> None:
    from tools.aurion_online_ready_gate_v2 import local_dryrun_smoke

    with tempfile.TemporaryDirectory() as td:
        tdp = Path(td)
        doc = local_dryrun_smoke(workdir=tdp / "wd", report_path=tdp / "smoke.json")

    assert doc["ok"], f"{doc['verdict']} failed={doc['failed_checks']}"
    assert doc["verdict"] == "AURION_ONLINE_TRUTH_PASS"
    # Ops auth must be proven through the public /api (blocked w/o key, ok with key).
    names = {c["name"]: c for c in doc["checks"]}
    assert names["ops_blocked_without_key"]["ok"], names["ops_blocked_without_key"]["detail"]
    assert names["ops_allowed_with_key"]["ok"], names["ops_allowed_with_key"]["detail"]
