"""Create a deterministic template for a schema patch (truth scopes).

Usage:
  python tools/new_schema_patch.py --workdir <AURION_DATA_DIR> --patch-id schema_001_example --from 1 --to 2

Output:
  patch_queue/proposed/<patch_id>.json
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any, Dict

from aurion_core.canonical_json import canonical_dumps
from aurion_core.truth import truth_hash

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--patch-id", required=True)
    ap.add_argument("--from", dest="from_v", type=int, required=True)
    ap.add_argument("--to", dest="to_v", type=int, required=True)
    args = ap.parse_args()

    workdir = Path(args.workdir)
    cur = truth_hash(workdir)

    patch: Dict[str, Any] = {
        "schema": "patch_spec_v1",
        "patch_id": args.patch_id,
        "patch_kind": "schema",
        "input_truth_hash": cur,
        "expected_truth_hash": None,
        "expected_invariants": ["INV_TRUTH_SCHEMA"],
        "migrations": {
            "from": args.from_v,
            "to": args.to_v,
            # actions are declarative; patch_runner_v2 will only apply allowlisted ops.
            "actions": [
                # Example:
                # {"op":"ensure_schema_version", "files":["players.json","villages.json"]}
                # {"op":"set_schema_version", "map":{"players.json":1}}
            ],
        },
        "acceptance_tests": [
            # Example:
            "tests/test_truth_schema_governance.py::test_truth_schema_governance",
        ],
        "rollback": {
            # For schema patches, rollback is normally snapshot-based.
            "kind": "snapshot",
        },
        "meta": {
            "note": "Fill migrations.actions + acceptance_tests, then create approval in ops/approvals/<patch_id>.json",
        },
    }

    out = workdir / "patch_queue" / "proposed" / f"{args.patch_id}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(canonical_dumps(patch) + "\n", encoding="utf-8")
    print(str(out))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
