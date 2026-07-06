"""Aurion Studio Alpha Gate v1 (Patches 744 + 745).

Final gate for the Studio Productization phase (731-745). Aggregates the Studio
product matrix (742), confirms the docs are present, and writes a Studio alpha
evidence pack.

Prints STUDIO_ALPHA_PASS or STUDIO_ALPHA_FAIL and writes
reports/STUDIO_ALPHA_EVIDENCE_744.md.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

_EVIDENCE_MD = ROOT / "reports" / "STUDIO_ALPHA_EVIDENCE_744.md"


def _step(name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def _write_evidence(matrix: dict[str, Any], steps: list[dict[str, Any]]) -> None:
    lines = [
        "# Studio Alpha Evidence (Patch 744)",
        "",
        f"**Verdict:** {'STUDIO_ALPHA_PASS' if all(s['ok'] for s in steps) else 'STUDIO_ALPHA_FAIL'}",
        "",
        "## Product Matrix (742)",
        "",
        f"- result: {matrix.get('verdict', '?')} ({matrix.get('passed', '?')}/{matrix.get('total', '?')})",
        "",
        "## Gate Steps",
        "",
        "| Step | Status |",
        "|------|--------|",
    ]
    for s in steps:
        lines.append(f"| {s['name']} | {'OK' if s['ok'] else 'FAIL'} |")
    lines += [
        "",
        "## Known limitations",
        "",
        "Studio is demo / payment-stub mode only — no production payments, no real",
        "delivery. See `reports/KNOWN_LIMITATIONS_ALPHA.md`.",
        "",
    ]
    safe = guard_repo_write(_EVIDENCE_MD)
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text("\n".join(lines), encoding="utf-8")


def run_gate(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    workdir.mkdir(parents=True, exist_ok=True)
    steps: list[dict[str, Any]] = []
    matrix: dict[str, Any] = {}

    try:
        from tools.studio_product_matrix_v2 import run_matrix
        matrix = run_matrix(workdir=workdir / "matrix", report_path=workdir / "matrix.json")
        steps.append(_step("studio_product_matrix_742", bool(matrix.get("ok")),
                           f"{matrix.get('passed')}/{matrix.get('total')}"))
    except (ImportError, OSError, KeyError, TypeError, ValueError, RuntimeError) as e:
        steps.append(_step("studio_product_matrix_742", False, str(e)))

    # docs present
    docs = {
        "manual_scenario_743": ROOT / "reports" / "STUDIO_MANUAL_TESTER_SCENARIO_743.md",
        "saas_matrix_cmd": ROOT / "cmd_legacy" / "RUN_STUDIO_SAAS_MATRIX.cmd",
    }
    for slug, path in docs.items():
        steps.append(_step(slug, path.exists(), "present" if path.exists() else "MISSING"))

    _write_evidence(matrix, steps)
    steps.append(_step("evidence_pack_744", _EVIDENCE_MD.exists(), str(_EVIDENCE_MD.name)))

    all_ok = all(s["ok"] for s in steps)
    failed = [s["name"] for s in steps if not s["ok"]]

    doc: dict[str, Any] = {
        "schema": "studio_alpha_gate_v1",
        "ok": all_ok,
        "verdict": "STUDIO_ALPHA_PASS" if all_ok else "STUDIO_ALPHA_FAIL",
        "passed": sum(1 for s in steps if s["ok"]),
        "total": len(steps),
        "failed_steps": failed,
        "steps": steps,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")

    print(f"\n{'='*52}", flush=True)
    print(f"  {doc['verdict']}  ({doc['passed']}/{doc['total']})", flush=True)
    if failed:
        print(f"  Failed: {failed}", flush=True)
    print(f"{'='*52}", flush=True)
    return doc


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--workdir", default=str(ROOT.parent / "_aurion_work_root" / "studio_alpha_745"))
    p.add_argument("--report", default=str(ROOT / "reports" / "studio_alpha_gate_745.json"))
    a = p.parse_args()
    doc = run_gate(
        workdir=guard_repo_write(Path(a.workdir).resolve()),
        report_path=guard_repo_write(Path(a.report).resolve()),
    )
    sys.exit(0 if doc["ok"] else 1)
