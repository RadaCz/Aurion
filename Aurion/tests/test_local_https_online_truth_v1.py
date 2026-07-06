"""HTTPS truth gate: the single-domain organism passes over a REAL TLS connection.

This is the closest local proof to "passes over a public HTTPS address": the same
Game + Studio + proxy, wrapped in TLS (self-signed), smoked over https:// with an
unverified client context. It exercises the exact HTTPS code path the public run
uses (TLS handshake, https URL handling, HTTPSConnection) — only the public host
and a CA-signed cert differ.

Skipped where openssl is unavailable (cert generation).
"""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

import pytest

pytestmark = [pytest.mark.gate, pytest.mark.e2e, pytest.mark.slow_io]


@pytest.mark.skipif(shutil.which("openssl") is None, reason="openssl not available for self-signed cert")
def test_local_https_online_truth_pass() -> None:
    from tools.aurion_online_ready_gate_v2 import local_dryrun_smoke

    with tempfile.TemporaryDirectory() as td:
        tdp = Path(td)
        doc = local_dryrun_smoke(workdir=tdp / "wd", report_path=tdp / "smoke.json", https=True)

    assert doc["ok"], f"{doc['verdict']} failed={doc['failed_checks']}"
    assert doc["verdict"] == "AURION_ONLINE_TRUTH_PASS"
    assert str(doc.get("base", "")).startswith("https://"), f"expected TLS base, got {doc.get('base')}"
    names = {c["name"]: c for c in doc["checks"]}
    assert names["ops_blocked_without_key"]["ok"]
    assert names["ops_allowed_with_key"]["ok"]
