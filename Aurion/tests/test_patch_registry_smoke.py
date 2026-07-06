import pytest

pytestmark = [pytest.mark.t0, pytest.mark.smoke]

import os
import json
from pathlib import Path

def test_patch_registry_roundtrip(tmp_path, monkeypatch):
    data_dir = tmp_path / "aurion_data"
    monkeypatch.setenv("AURION_DATA_DIR", str(data_dir))

    # Import after env set so config resolves correctly
    from aurion.patches.patch_registry import load_registry, save_registry, record_patch_run, list_patch_status

    r = load_registry()
    assert r["status"] == "ok"
    assert "registry" in r

    manifest = {"version": "0.1.0", "entries": []}
    s = save_registry(manifest)
    assert s["status"] == "ok"

    rec = record_patch_run(patch_id="TEST_001", status="ok", sha256="00" * 32, runtime=0.0, notes=["smoke"])
    assert rec["status"] == "ok"

    lst = list_patch_status()
    assert lst["status"] == "ok"
    assert any(e.get("id") == "TEST_001" for e in lst.get("entries", []))

