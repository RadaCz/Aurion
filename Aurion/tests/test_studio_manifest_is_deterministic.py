from __future__ import annotations
import pytest

pytestmark = [pytest.mark.studio]

from pathlib import Path

def test_studio_manifest_is_deterministic(tmp_path: Path) -> None:
    from studio.deliverables import record_deliverable, list_deliverables

    wd = str(tmp_path)

    a = record_deliverable(
        wd,
        order_id="o1",
        stage="demo",
        run_id="r1",
        sha256="0" * 64,
        zip_relpath="exports/demo.zip",
        key_files=["README.md"],
    )
    b = record_deliverable(
        wd,
        order_id="o1",
        stage="demo",
        run_id="r1",
        sha256="0" * 64,
        zip_relpath="exports\\demo.zip",
        key_files=["README.md"],
    )

    # Idempotent: identical deliverable not duplicated.
    assert a["id"] == b["id"]
    items = list_deliverables(wd)
    assert len(items) == 1

    mf = (tmp_path / "exports" / "manifest.json").read_text(encoding="utf-8")
    # sort_keys=True in writer => stable key order in JSON text.
    assert '"items"' in mf
