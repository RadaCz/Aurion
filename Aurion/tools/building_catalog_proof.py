from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

from aurion_core.canonical_json import canonical_dumps


def _load_catalog(repo_root: Path) -> Dict[str, Any]:
    p = repo_root / "game" / "content" / "villages" / "buildings_v1.json"
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return {}
    return obj if isinstance(obj, dict) else {}


def _find_cycles(edges: Dict[str, Set[str]]) -> List[List[str]]:
    cycles: List[List[str]] = []
    visiting: Set[str] = set()
    visited: Set[str] = set()

    def dfs(n: str, stack: List[str]) -> None:
        if n in visited:
            return
        if n in visiting:
            if n in stack:
                i = stack.index(n)
                cycles.append(stack[i:] + [n])
            return
        visiting.add(n)
        stack.append(n)
        for m in sorted(edges.get(n, set())):
            dfs(m, stack)
        stack.pop()
        visiting.remove(n)
        visited.add(n)

    for n in sorted(edges.keys()):
        dfs(n, [])
    return cycles


def export_building_catalog_proof(*, work_root: Path) -> None:
    repo_root = Path(__file__).resolve().parents[1]
    doc = _load_catalog(repo_root)

    violations: List[Dict[str, Any]] = []
    buildings = doc.get("buildings") if isinstance(doc, dict) else None

    if str(doc.get("schema") or "") != "buildings_v1":
        violations.append({"code": "schema_mismatch"})

    if not isinstance(buildings, dict) or not buildings:
        violations.append({"code": "buildings_missing"})
        buildings = {}

    edges: Dict[str, Set[str]] = {}
    for bkey in sorted([str(k) for k in buildings.keys() if isinstance(k, str)]):
        spec = buildings.get(bkey)
        if not isinstance(spec, dict):
            violations.append({"code": "building_invalid", "building": bkey})
            continue

        ml = spec.get("max_level")
        bt = spec.get("build_time_ticks")
        costs = spec.get("costs")
        prereq = spec.get("prereq")

        try:
            if int(ml or 0) <= 0:
                violations.append({"code": "max_level_invalid", "building": bkey})
        except (ValueError, TypeError):
            violations.append({"code": "max_level_invalid", "building": bkey})

        try:
            if int(bt or 0) <= 0:
                violations.append({"code": "build_time_invalid", "building": bkey})
        except (ValueError, TypeError):
            violations.append({"code": "build_time_invalid", "building": bkey})

        if not isinstance(costs, dict) or not costs:
            violations.append({"code": "costs_missing", "building": bkey})
        else:
            for rk in sorted([str(k) for k in costs.keys() if isinstance(k, str)]):
                try:
                    if int(costs.get(rk) or 0) <= 0:
                        violations.append({"code": "cost_invalid", "building": bkey, "resource": rk})
                except (ValueError, TypeError):
                    violations.append({"code": "cost_invalid", "building": bkey, "resource": rk})

        if prereq is None:
            prereq = {}
        if not isinstance(prereq, dict):
            violations.append({"code": "prereq_invalid", "building": bkey})
            prereq = {}

        deps: Set[str] = set()
        for pk in sorted([str(k) for k in prereq.keys() if isinstance(k, str)]):
            deps.add(pk)
            try:
                if int(prereq.get(pk) or 0) <= 0:
                    violations.append({"code": "prereq_level_invalid", "building": bkey, "requires": pk})
            except (ValueError, TypeError):
                violations.append({"code": "prereq_level_invalid", "building": bkey, "requires": pk})
        edges[bkey] = deps

    for cyc in _find_cycles(edges):
        violations.append({"code": "prereq_cycle", "cycle": cyc})

    report: Dict[str, Any] = {
        "schema": "building_catalog_proof_v1",
        "ok": bool(len(violations) == 0),
        "violations_total": int(len(violations)),
        "violations": violations,
    }

    out_dir = Path(str(work_root)) / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "building_catalog_proof.json").write_text(canonical_dumps(report) + "\n", encoding="utf-8")


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--work-root", required=True)
    args = ap.parse_args()
    export_building_catalog_proof(work_root=Path(str(args.work_root)))


if __name__ == "__main__":
    main()
