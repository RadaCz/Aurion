"""Truth schema migration tool (MVP).

Upgrades existing truth JSON files in a workdir to include required
`schema_version` fields and validates them.

Conservative: only injects missing schema_version for known truth files.
No deep structural migrations yet.
"""

from __future__ import annotations

import argparse, json
from pathlib import Path
from typing import Any, Dict

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write
from aurion_core.truth import TruthContract, append_event
from aurion_core.schema_registry import ensure_schema_version, validate_doc


def _read_json(p: Path) -> Dict[str, Any]:
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def _write_json(p: Path, obj: Dict[str, Any]) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(canonical_dumps(obj) + "\n", encoding="utf-8")


def migrate(workdir: Path) -> Dict[str, Any]:
    contract = TruthContract.v1()
    changed = []
    validated = []
    errors = []

    for rel in contract.truth_files:
        if not rel.endswith(".json"):
            continue
        p = workdir / rel
        if not p.exists():
            continue
        try:
            doc = _read_json(p)
            before = json.dumps(doc, sort_keys=True, ensure_ascii=False)
            doc2 = ensure_schema_version(p.name, doc)
            validate_doc(p.name, doc2)
            after = json.dumps(doc2, sort_keys=True, ensure_ascii=False)
            if before != after:
                _write_json(p, doc2)
                changed.append(rel)
            validated.append(rel)
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            errors.append({"file": rel, "error": type(e).__name__})

    res = {
        "schema": "truth_migrate_report_v1",
        "changed": changed,
        "validated": validated,
        "errors": errors,
        "ok": len(errors) == 0,
    }

    append_event(workdir, event={
        "schema": "truth_event_v1",
        "type": "TRUTH_MIGRATE",
        "changed": changed,
        "ok": res["ok"],
    })

    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--out", default="ops/truth_migrate_report.json")
    args = ap.parse_args()

    workdir = Path(args.workdir)
    rep = migrate(workdir)
    outp = guard_repo_write(workdir / args.out)
    outp.parent.mkdir(parents=True, exist_ok=True)
    outp.write_text(canonical_dumps(rep) + "\n", encoding="utf-8")
    return 0 if rep["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
