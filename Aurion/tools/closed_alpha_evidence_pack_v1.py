"""Aurion Closed Alpha Evidence Pack v1 (Patch 638).

Generates:
  reports/closed_alpha_evidence_638.json
  reports/closed_alpha_evidence_638.md

Content:
  - pytest gate status (manifest check only — no full run here)
  - Game demo status (from beta readiness matrix)
  - Studio demo status
  - Portal status
  - Export proof status
  - Known limitations
  - Skipped tests list
  - Manual test checklist pointer
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

# Scope limits that always apply regardless of implementation depth.
_BASE_LIMITATIONS = [
    "PvP: basic battle resolver only — full matchmaking not implemented",
    "DAO: basic param vote only — no governance UI",
    "Studio: demo/payment-stub mode only — no production payments, no real delivery",
    "Telegram: MVP parity maintained — no additional Telegram-native features yet",
    "Mafia: basic extort/sabotage wired — counterplay not implemented",
]

# Per-system reconciled limitation text. Each entry maps a game_mvp_matrix slug
# fragment to (implemented_text, not_implemented_text). The evidence pack picks
# the line that matches what the Game MVP Matrix actually reports, so the two
# documents can never contradict each other (Patch 672).
_RECONCILED_SYSTEMS = [
    ("hero",     "Hero: basic HERO_CREATE wired — class abilities and equipment slots in progress",
                 "Hero: not yet implemented (planned 644)"),
    ("research", "Research: RESEARCH_START wired — full tech tree UI not yet rendered",
                 "Research: not yet implemented (planned 642)"),
    ("crafting", "Crafting/Shards: alchemy/salvage wired — full recipe catalog UI in progress",
                 "Crafting/Shards: not yet implemented (planned 643)"),
]

_TAIL_LIMITATIONS = [
    "No public launch — closed alpha for testing only",
]

_MANUAL_CHECKLIST_PATH = "reports/CLOSED_ALPHA_MANUAL_CHECKLIST.md"


def _collect_game_mvp_matrix() -> tuple[dict[str, Any], set[str]]:
    """Read reports/game_mvp_matrix_650.json. Return (summary, implemented_slugs)."""
    path = ROOT / "reports" / "game_mvp_matrix_650.json"
    if not path.exists():
        return {"ok": False, "detail": "game_mvp_matrix_650.json not generated"}, set()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        results = data.get("results") or []
        implemented = {
            str(r.get("slug") or "")
            for r in results
            if isinstance(r, dict) and r.get("ok") is True
        }
        return {
            "ok": bool(data.get("ok")),
            "passed": data.get("passed"),
            "total": data.get("total"),
        }, implemented
    except (json.JSONDecodeError, OSError, TypeError) as e:
        return {"ok": False, "detail": str(e)}, set()


def _reconcile_limitations(implemented_slugs: set[str]) -> list[str]:
    """Build known_limitations consistent with the Game MVP Matrix.

    If the matrix marks a system implemented, its limitation describes the depth
    cap (e.g. "basic ... wired") rather than "not yet implemented". This is the
    core of the Evidence Reconciliation Gate (Patch 672): the evidence pack must
    never claim a feature is missing that the matrix reports as implemented.
    """
    def _impl(fragment: str) -> bool:
        return any(fragment in slug for slug in implemented_slugs)

    lims = list(_BASE_LIMITATIONS)
    for fragment, implemented_text, missing_text in _RECONCILED_SYSTEMS:
        lims.append(implemented_text if _impl(fragment) else missing_text)
    lims.extend(_TAIL_LIMITATIONS)
    return lims


def _collect_pytest_gate() -> dict[str, Any]:
    manifest = ROOT / "tests" / "TEST_MANIFEST.json"
    if not manifest.exists():
        return {"ok": False, "detail": "TEST_MANIFEST.json missing"}
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
        n = len(data.get("files") or data) if isinstance(data, (dict, list)) else 0
        return {"ok": True, "detail": f"TEST_MANIFEST present ({n} entries)"}
    except (json.JSONDecodeError, OSError, TypeError) as e:
        return {"ok": False, "detail": str(e)}


def _collect_beta_matrix() -> dict[str, Any]:
    try:
        from tools.beta_readiness_matrix_v1 import build_matrix
        doc = build_matrix()
        return {
            "ok": doc["overall"] == "GREEN",
            "overall": doc["overall"],
            "counts": doc["counts"],
            "total": doc["total"],
        }
    except (ImportError, OSError, KeyError, TypeError) as e:
        return {"ok": False, "detail": str(e)}


def _collect_skipped_tests() -> list[str]:
    skipped: list[str] = []
    tests_dir = ROOT / "tests"
    for f in sorted(tests_dir.glob("test_*.py")):
        src = f.read_text(encoding="utf-8")
        if "--run-ui" in src and "pytest.skip" in src:
            skipped.append(str(f.relative_to(ROOT).as_posix()))
    return skipped


def build_evidence(*, report_json: Path, report_md: Path) -> dict[str, Any]:
    today = str(date.today())

    pytest_gate = _collect_pytest_gate()
    beta_matrix = _collect_beta_matrix()
    game_mvp_matrix, implemented_slugs = _collect_game_mvp_matrix()
    known_limitations = _reconcile_limitations(implemented_slugs)
    skipped = _collect_skipped_tests()

    # Individual area verdicts from matrix
    areas: dict[str, Any] = {}
    if beta_matrix.get("ok"):
        try:
            from tools.beta_readiness_matrix_v1 import build_matrix
            doc = build_matrix()
            by_area: dict[str, list[str]] = {}
            for it in doc["items"]:
                by_area.setdefault(it["area"], [])
                if it["status"] != "GREEN":
                    by_area[it["area"]].append(it["name"])
            for area in ("infra", "game", "studio", "portal", "demo"):
                not_green = by_area.get(area, [])
                areas[area] = {"ok": len(not_green) == 0, "not_green": not_green}
        except (ImportError, OSError, KeyError, TypeError):
            pass

    checklist_exists = (ROOT / _MANUAL_CHECKLIST_PATH).exists()

    overall_ok = pytest_gate["ok"] and beta_matrix.get("ok", False)

    doc: dict[str, Any] = {
        "schema": "closed_alpha_evidence_638",
        "date": today,
        "overall_ok": overall_ok,
        "pytest_gate": pytest_gate,
        "beta_readiness_matrix": beta_matrix,
        "game_mvp_matrix": game_mvp_matrix,
        "areas": areas,
        "known_limitations": known_limitations,
        "limitations_reconciled_with_matrix": True,
        "skipped_tests": skipped,
        "manual_checklist": {
            "path": _MANUAL_CHECKLIST_PATH,
            "exists": checklist_exists,
        },
    }

    safe_json = guard_repo_write(report_json)
    safe_json.parent.mkdir(parents=True, exist_ok=True)
    safe_json.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")

    _write_md(doc, guard_repo_write(report_md))
    return doc


def _write_md(doc: dict[str, Any], path: Path) -> None:
    bm = doc["beta_readiness_matrix"]
    c = bm.get("counts", {})
    lines = [
        "# Aurion Closed Alpha Evidence Pack",
        "",
        f"**Date:** {doc['date']}",
        f"**Overall:** {'PASS' if doc['overall_ok'] else 'FAIL'}",
        "",
        "## Gates",
        "",
        "| Gate | Status | Detail |",
        "|------|--------|--------|",
        f"| pytest manifest | {'OK' if doc['pytest_gate']['ok'] else 'FAIL'} | {doc['pytest_gate']['detail']} |",
        f"| beta readiness matrix | {'OK' if bm.get('ok') else 'FAIL'} | overall={bm.get('overall','?')} GREEN={c.get('GREEN',0)} YELLOW={c.get('YELLOW',0)} RED={c.get('RED',0)} |",
        f"| game mvp matrix | {'OK' if doc.get('game_mvp_matrix', {}).get('ok') else 'FAIL'} | passed={doc.get('game_mvp_matrix', {}).get('passed','?')}/{doc.get('game_mvp_matrix', {}).get('total','?')} |",
        "",
        "## Area Status",
        "",
        "| Area | Status |",
        "|------|--------|",
    ]
    for area, info in doc.get("areas", {}).items():
        sym = "OK" if info.get("ok") else "FAIL"
        not_green = info.get("not_green", [])
        detail = ", ".join(not_green) if not_green else "all green"
        lines.append(f"| {area} | {sym} — {detail} |")

    lines += [
        "",
        "## Known Limitations",
        "",
    ]
    for lim in doc["known_limitations"]:
        lines.append(f"- {lim}")

    lines += [
        "",
        "## Skipped Tests (opt-in only)",
        "",
    ]
    if doc["skipped_tests"]:
        for t in doc["skipped_tests"]:
            lines.append(f"- `{t}`")
    else:
        lines.append("- none")

    lines += [
        "",
        "## Manual Test Checklist",
        "",
        f"Path: `{doc['manual_checklist']['path']}`",
        f"Exists: {'yes' if doc['manual_checklist']['exists'] else 'no — run patch 686 to generate'}",
        "",
        "---",
        f"*Closed Alpha Evidence Pack — {doc['date']}*",
        "",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Aurion Closed Alpha Evidence Pack v1")
    parser.add_argument("--json", default=str(ROOT / "reports" / "closed_alpha_evidence_638.json"))
    parser.add_argument("--md", default=str(ROOT / "reports" / "closed_alpha_evidence_638.md"))
    args = parser.parse_args(argv)
    try:
        doc = build_evidence(
            report_json=guard_repo_write(Path(str(args.json)).resolve()),
            report_md=guard_repo_write(Path(str(args.md)).resolve()),
        )
        bm = doc["beta_readiness_matrix"]
        print(f"[EVIDENCE] overall_ok={doc['overall_ok']} matrix={bm.get('overall','?')} "
              f"limitations={len(doc['known_limitations'])} skipped={len(doc['skipped_tests'])}")
        return 0 if doc["overall_ok"] else 1
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        print(f"[EVIDENCE] EXCEPTION: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
