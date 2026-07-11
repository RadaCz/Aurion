#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Release-candidate gate (v661) — one "can ship / can't ship" verdict.

Unifies the critical gates so nobody marks a release ready by accident. Runs a curated set of gate
tests (freeze, service size, layer separation, manifest, golden baseline, golden loop v1/v2, command
contracts, combat depth, Studio custom_ai HTTP E2E, docs truth, hygiene guards), then:

  - Browser DOM-click loop: a SKIP is acceptable locally but a BLOCKER in --release-candidate mode
    when Chromium is available (so a real RC is never green without the real browser test).
  - Public smoke + exposure gate: run only when --base <url> is given; their absence BLOCKS a real RC.

Verdict: AURION_RELEASE_CANDIDATE_PASS, or a specific
  AURION_RELEASE_CANDIDATE_BLOCKED_<TESTS|BROWSER|PUBLIC_URL>.
Outputs: reports/release_candidate_v1.json / .md ; exit 0 on PASS, 1 otherwise.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_CRITICAL_GATE_TESTS = [
    "tests/test_freeze_manifest_verify.py",
    "tests/test_service_size_contract_v1.py",
    "tests/test_layer_separation_contract_v1.py",
    "tests/test_test_manifest_v1.py",
    "tests/test_game_golden_baseline.py",
    "tests/test_play_html_command_contracts_v1.py",
    "tests/test_play_html_golden_loop_v1.py",
    "tests/test_golden_loop_browser_v1.py",
    "tests/test_combat_loop_depth_v1.py",
    "tests/test_quick_actions_route_contract_v1.py",
    "tests/test_market_read_route_v1.py",
    "tests/test_market_session_route_v1.py",
    "tests/test_gdd_gap_loot_loop_v1.py",
    "tests/test_player_flow_contract_v1.py",
    "tests/test_player_flow_first_hour_v1.py",
    "tests/test_first_session_autoplayer_v1.py",
    "tests/test_balance_first_hour_v1.py",
    "tests/test_studio_custom_ai_http_e2e_v1.py",
    "tests/test_docs_truth_milestones_v1.py",
    "tests/test_version_truth.py",
    "tests/test_docs_current_version.py",
    "tests/test_docs_truth_v666_archive.py",
    "tests/test_repo_hygiene_v1.py",
    "tests/test_play_ui_static_complete_v1.py",
    "tests/test_ui_runtime_smoke_v1.py",
    "tests/test_cmd_root_budget_v1.py",
    "tests/test_phase_b_readiness_gate_v1.py",
    "tests/test_aurion_start_verify_tiers_v1.py",
    "tests/test_forbidden_patterns.py",
    "tests/test_ops_no_exception_handlers.py",
    "tests/test_ops_json_dumps_sort_keys_guard.py",
    "tests/test_test_hygiene_guards.py",
    "tests/test_portal_landing_v1.py",
    "tests/test_portal_onboard_stub_v1.py",
    "tests/test_portal_funnel_v1.py",
    "tests/test_studio_session_stub_v1.py",
    "tests/test_session_cookie_stub_v1.py",
    "tests/test_implementation_todo_v1.py",
    "tests/test_implementation_todo_v2.py",
    "tests/test_implementation_todo_v3.py",
    "tests/test_implementation_todo_v4.py",
    "tests/test_implementation_todo_v5.py",
    "tests/test_implementation_todo_v6.py",
    "tests/test_implementation_todo_v7.py",
    "tests/test_implementation_todo_v8.py",
    "tests/test_implementation_todo_v8b_layout_onboard.py",
    "tests/test_backend_frontend_gap_v1.py",
    "tests/test_implementation_todo_v9.py",
    "tests/test_vertical_slice_combat_v1.py",
    "tests/test_implementation_todo_v10.py",
    "tests/test_implementation_todo_v11.py",
    "tests/test_expedition_dungeon_ui_v1.py",
    "tests/test_playable_beta_gate_v1.py",
    "tests/test_human_playtest_wiring_v1.py",
    "tests/test_mafia_read_route_v1.py",
    "tests/test_open_beta_browser_gate_v1.py",
    "tests/test_action_preview_parity_v699_v1.py",
    "tests/test_single_primary_cta_v699_v1.py",
    "tests/test_travian_core_wiring_v699_v1.py",
]


def _chromium_ready() -> bool:
    try:
        from playwright.sync_api import sync_playwright, Error as _PWError
    except ImportError:
        return False
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            b.close()
        return True
    except (_PWError, OSError, ValueError, TypeError, RuntimeError, AssertionError) as e:
        _ = e
        return False


def _gate_tests_detail(returncode: int, stdout: str) -> str:
    """One-line step detail. On failure, surface which test(s) failed and why —
    not just the final tally — so a BLOCKED verdict is actionable without a
    second manual re-run. pytest's own summary lines ("FAILED path::test -
    reason") appear before the final tally line; pull those in too."""
    lines = (stdout or "").strip().splitlines()
    if not lines:
        return ""
    if returncode == 0:
        return lines[-1]
    failed_lines = [ln for ln in lines if ln.startswith("FAILED ") or ln.startswith("ERROR ")]
    detail = (" | ".join(failed_lines) + " | " if failed_lines else "") + lines[-1]
    return detail[:2000]


def run_release_candidate(*, base_url: str | None = None, release_candidate: bool = False) -> Dict[str, Any]:
    steps: List[Dict[str, Any]] = []

    def step(name: str, ok: bool, detail: str = "") -> None:
        steps.append({"name": name, "ok": bool(ok), "detail": str(detail)})

    # 1) Critical gate tests (one pytest invocation).
    r = subprocess.run([sys.executable, "-m", "pytest", "-n", "auto", "-q", "-p", "no:cacheprovider", *_CRITICAL_GATE_TESTS],
                       cwd=str(ROOT), capture_output=True, text=True)
    step("critical_gate_tests", r.returncode == 0, _gate_tests_detail(r.returncode, r.stdout))

    # 2) Browser DOM-click loop — skipped when golden_loop_browser already in critical pytest batch.
    if "tests/test_golden_loop_browser_v1.py" not in _CRITICAL_GATE_TESTS:
        chromium = _chromium_ready()
        if chromium:
            rb = subprocess.run([sys.executable, "-m", "tools.play_html_browser_gate_v1"],
                                cwd=str(ROOT), capture_output=True, text=True)
            step("browser_dom_click_loop", rb.returncode == 0, "PLAY_HTML_BROWSER_LOOP" + ("_PASS" if rb.returncode == 0 else "_FAIL"))
        else:
            step("browser_dom_click_loop", not release_candidate, "SKIP_NO_CHROMIUM")
    else:
        step("browser_dom_click_loop", True, "COVERED_BY_critical_gate_tests")

    # 3) Public smoke + exposure (only meaningful against a real base URL).
    if base_url:
        rp = subprocess.run([sys.executable, "-m", "tools.aurion_online_smoke_v2", "--base", base_url],
                            cwd=str(ROOT), capture_output=True, text=True)
        step("public_smoke", rp.returncode == 0, (rp.stdout or "")[-160:].strip())
    else:
        step("public_smoke", not release_candidate,
             "skipped: no --base URL" + (" (BLOCKER in --release-candidate)" if release_candidate else " (local mode)"))

    ok = all(s["ok"] for s in steps)
    if ok:
        verdict = "AURION_RELEASE_CANDIDATE_PASS"
    elif not steps[0]["ok"]:
        verdict = "AURION_RELEASE_CANDIDATE_BLOCKED_TESTS"
    elif not steps[1]["ok"]:
        verdict = "AURION_RELEASE_CANDIDATE_BLOCKED_BROWSER"
    else:
        verdict = "AURION_RELEASE_CANDIDATE_BLOCKED_PUBLIC_URL"
    return {"schema": "release_candidate_v1", "ok": ok, "verdict": verdict,
            "release_candidate_mode": bool(release_candidate), "base_url": base_url or "", "steps": steps}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=None, help="public base URL (enables public smoke; required for a real RC)")
    ap.add_argument("--release-candidate", action="store_true",
                    help="strict mode: a skipped browser loop or missing --base is a BLOCKER")
    args = ap.parse_args(argv)
    from aurion_core.path_policy import guard_repo_write  # gate tools must guard their writes
    doc = run_release_candidate(base_url=args.base, release_candidate=args.release_candidate)
    reports = ROOT / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    guard_repo_write(Path(reports / "release_candidate_v1.json").resolve()).write_text(
        json.dumps(doc, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    guard_repo_write(Path(reports / "release_candidate_v1.md").resolve()).write_text(
        f"# Release Candidate — {doc['verdict']}\n\n"
        + "\n".join(f"- [{'PASS' if s['ok'] else 'FAIL'}] **{s['name']}** — {s['detail']}" for s in doc["steps"]) + "\n",
        encoding="utf-8")
    print(f"[RELEASE_CANDIDATE] {doc['verdict']}")
    for s in doc["steps"]:
        print(f"  [{'PASS' if s['ok'] else 'FAIL'}] {s['name']} — {s['detail']}")
    return 0 if doc["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
