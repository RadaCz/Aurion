"""Aurion Closed Alpha Candidate Gate v1 (Patch 640).

Sequence:
  1. Freeze manifest verify (TEST_MANIFEST.json up-to-date)
  2. Beta Readiness Matrix (all GREEN)
  3. Product Demo Runner v2 (AURION_PRODUCT_DEMO_PASS)
  4. Demo State Reset
  5. Product Demo Runner v2 again (AURION_PRODUCT_DEMO_PASS after reset)
  6. Closed Alpha Evidence Pack

Final verdict:
  CLOSED_ALPHA_CANDIDATE_PASS  -- all steps ok
  CLOSED_ALPHA_CANDIDATE_FAIL  -- one or more steps failed

Exit codes:
  0 -- PASS
  1 -- FAIL
  2 -- exception
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

_PASS = "CLOSED_ALPHA_CANDIDATE_PASS"
_FAIL = "CLOSED_ALPHA_CANDIDATE_FAIL"


def _section(title: str) -> None:
    print(f"\n{'=' * 64}")
    print(f"  {title}")
    print(f"{'=' * 64}")


def _step(name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    sym = "[OK]" if ok else "[!!]"
    sep = " -- " if detail else ""
    print(f"  {sym} {name}{sep}{detail}")
    return {"name": name, "ok": ok, "detail": detail}


def _verify_manifest() -> dict[str, Any]:
    _section("STEP 1 -- Freeze Manifest Verify")
    import json as _json
    import time
    # R14 BLOK C (2026-07-15) — precise cause diagnosis:
    # under pytest -n auto, other tests scan tests/*.py and other tests
    # regenerate TEST_MANIFEST.json (test_test_manifest_v1 itself, and
    # any slice that adds a test file). The compare between
    # build_manifest() (fresh scan) and the on-disk file races those
    # writes. Retry twice with a 300ms gap: a real staleness persists
    # across retries; a parallel-load race window closes in <100ms.
    try:
        from tools.tests_manifest import build_manifest
        manifest_path = ROOT / "tests" / "TEST_MANIFEST.json"
        if not manifest_path.exists():
            return _step("manifest_exists", False, "TEST_MANIFEST.json missing")
        ok = False
        detail = ""
        for attempt in range(3):
            expected = _json.dumps(build_manifest(ROOT), sort_keys=True,
                                    ensure_ascii=False, separators=(",", ":")) + "\n"
            actual = manifest_path.read_text(encoding="utf-8")
            if actual == expected:
                ok = True
                detail = "TEST_MANIFEST.json matches build_manifest()"
                if attempt > 0:
                    detail += f" (matched on retry {attempt})"
                break
            detail = "TEST_MANIFEST.json is STALE — run build_manifest"
            if attempt < 2:
                time.sleep(0.3)
        return _step("manifest_up_to_date", ok, detail)
    except (ImportError, OSError, TypeError) as e:
        return _step("manifest_up_to_date", False, str(e))


def _run_beta_matrix() -> dict[str, Any]:
    _section("STEP 2 -- Beta Readiness Matrix")
    try:
        from tools.beta_readiness_matrix_v1 import build_matrix
        doc = build_matrix()
        c = doc["counts"]
        ok = doc["overall"] == "GREEN"
        print(f"  -> Matrix: {doc['overall']}  GREEN={c['GREEN']} YELLOW={c['YELLOW']} RED={c['RED']}")
        return _step("beta_readiness_matrix_green", ok,
                     f"overall={doc['overall']} total={doc['total']}")
    except (ImportError, OSError, KeyError, TypeError) as e:
        return _step("beta_readiness_matrix_green", False, str(e))


def _run_product_demo(workdir: Path, label: str) -> dict[str, Any]:
    _section(f"STEP -- Product Demo ({label})")
    try:
        from tools.product_demo_runner_v2 import run_demo
        demo_workdir = workdir / f"demo_{label.lower().replace(' ', '_')}"
        doc = run_demo(
            workdir=demo_workdir,
            json_path=workdir / f"demo_{label.lower().replace(' ', '_')}.json",
            md_path=workdir / f"demo_{label.lower().replace(' ', '_')}.md",
        )
        ok = doc["verdict"] == "AURION_PRODUCT_DEMO_PASS"
        return _step(f"product_demo_{label.lower().replace(' ', '_')}", ok,
                     doc["verdict"])
    except (ImportError, OSError, KeyError, TypeError, RuntimeError) as e:
        return _step(f"product_demo_{label.lower().replace(' ', '_')}", False, str(e))


def _run_reset() -> dict[str, Any]:
    _section("STEP 4 -- Demo State Reset")
    try:
        from tools.reset_demo_state_v1 import reset_demo_state
        result = reset_demo_state(dry_run=False)
        ok = len(result["errors"]) == 0
        n = len(result["deleted"])
        print(f"  -> Reset: cleaned {n} path(s), {len(result['errors'])} error(s)")
        return _step("demo_state_reset", ok,
                     f"deleted={n} errors={len(result['errors'])}")
    except (ImportError, OSError, TypeError) as e:
        return _step("demo_state_reset", False, str(e))


def _run_evidence(workdir: Path) -> dict[str, Any]:
    _section("STEP 6 -- Closed Alpha Evidence Pack")
    try:
        from tools.closed_alpha_evidence_pack_v1 import build_evidence
        doc = build_evidence(
            report_json=workdir / "evidence.json",
            report_md=workdir / "evidence.md",
        )
        ok = doc["overall_ok"]
        bm = doc["beta_readiness_matrix"]
        print(f"  -> Evidence: overall_ok={ok} matrix={bm.get('overall','?')} "
              f"limitations={len(doc['known_limitations'])}")
        return _step("closed_alpha_evidence_pack", ok,
                     f"overall_ok={ok} limitations={len(doc['known_limitations'])}")
    except (ImportError, OSError, KeyError, TypeError) as e:
        return _step("closed_alpha_evidence_pack", False, str(e))


def run_gate(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    import shutil
    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)

    steps: list[dict[str, Any]] = []

    steps.append(_verify_manifest())
    steps.append(_run_beta_matrix())
    steps.append(_run_product_demo(workdir, "run1"))
    steps.append(_run_reset())
    steps.append(_run_product_demo(workdir, "run2"))
    steps.append(_run_evidence(workdir))

    failed = [s["name"] for s in steps if not s["ok"]]
    ok = len(failed) == 0
    verdict = _PASS if ok else _FAIL

    _section("VERDICT")
    if ok:
        print(f"\n  {_PASS}")
    else:
        print(f"\n  {_FAIL} -- {len(failed)} step(s) failed:")
        for f in failed:
            print(f"    - {f}")
    print()

    doc: dict[str, Any] = {
        "schema": "closed_alpha_gate_v1",
        "verdict": verdict,
        "ok": ok,
        "steps": steps,
        "failed": failed,
    }

    safe = guard_repo_write(report_path)
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Aurion Closed Alpha Candidate Gate v1")
    parser.add_argument(
        "--workdir",
        default=str(ROOT.parent / "_aurion_work_root" / "closed_alpha_gate_v1"),
    )
    parser.add_argument("--report", default=str(ROOT / "reports" / "closed_alpha_gate_v1.json"))
    args = parser.parse_args(argv)
    try:
        workdir = guard_repo_write(Path(str(args.workdir)).resolve())
        report_path = guard_repo_write(Path(str(args.report)).resolve())
        doc = run_gate(workdir=workdir, report_path=report_path)
        return 0 if doc["ok"] else 1
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        print(f"\n[GATE] EXCEPTION: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
