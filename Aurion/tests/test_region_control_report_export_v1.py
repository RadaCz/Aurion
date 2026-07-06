from __future__ import annotations

import json
import tempfile
from pathlib import Path

from tools.region_control_report_export import export_region_control_report


def test_region_control_report_export_writes_report_and_is_deterministic_v1() -> None:
    with tempfile.TemporaryDirectory() as d1, tempfile.TemporaryDirectory() as d2:
        w1 = Path(d1)
        w2 = Path(d2)

        # Minimal TRUTH files.
        vdoc = {
            "schema": "villages_v0",
            "villages": {
                "v1": {"owner_id": "p1", "x": 0, "y": 0},
                "v2": {"owner_id": "p2", "x": 1, "y": 1},
                "v3": {"owner_id": "p1", "x": 12, "y": 0},
            },
        }
        adoc = {
            "schema": "alliances_v0",
            "alliances": {"A": {"tag": "A"}, "B": {"tag": "B"}},
            "member_of": {"p1": "A", "p2": "B"},
        }

        w1.joinpath("villages.json").write_text(json.dumps(vdoc, ensure_ascii=False, sort_keys=True), encoding="utf-8")
        w1.joinpath("alliances.json").write_text(json.dumps(adoc, ensure_ascii=False, sort_keys=True), encoding="utf-8")
        w2.joinpath("villages.json").write_text(json.dumps(vdoc, ensure_ascii=False, sort_keys=True), encoding="utf-8")
        w2.joinpath("alliances.json").write_text(json.dumps(adoc, ensure_ascii=False, sort_keys=True), encoding="utf-8")

        export_region_control_report(work_root=w1, region_size=10)
        export_region_control_report(work_root=w2, region_size=10)

        p1 = w1 / "reports" / "region_control_v1.json"
        p2 = w2 / "reports" / "region_control_v1.json"
        assert p1.is_file()
        assert p2.is_file()

        r1 = json.loads(p1.read_text(encoding="utf-8"))
        r2 = json.loads(p2.read_text(encoding="utf-8"))

        assert r1.get("schema") == "region_control_v1"
        assert r2.get("schema") == "region_control_v1"
        assert r1 == r2

        # Expect at least one region winner and dominance map.
        assert isinstance(r1.get("regions"), dict)
        assert isinstance(r1.get("dominance"), dict)
