from __future__ import annotations

import json
from pathlib import Path


def test_truth_jsonl_canonical_invariant_flags_non_canonical(tmp_path: Path) -> None:
    """Non-canonical JSONL lines in truth logs must be a hard invariant failure."""

    # minimal workdir structure
    workdir = tmp_path / "workdir"
    (workdir / "ops").mkdir(parents=True, exist_ok=True)

    # Create a truth JSONL file with a non-canonical line (keys out of order).
    # canonical_dumps would sort keys as {"a":1,"b":2}
    (workdir / "commands.jsonl").write_text('{"b":2,"a":1}\n', encoding="utf-8")

    # Also create required truth json so invariant runner can read tick.
    (workdir / "world.json").write_text('{"schema":"world_v1","schema_version":1,"tick":0,"seed":1}\n', encoding="utf-8")

    from tools.invariant_runner import run

    rc = run(workdir, "ops/invariant_report.json")
    assert rc != 0
    rep = json.loads((workdir / "ops" / "invariant_report.json").read_text(encoding="utf-8"))
    hard = rep.get("violations", {}).get("hard", [])
    assert any(v.get("id") == "INV_TRUTH_JSONL_CANONICAL" for v in hard)
