"""Backlog engine.

Autonomy requires a persistent backlog that is generated from failures and proofs.

This module is intentionally conservative:
  - it *only* generates backlog items from known machine reports
  - it never mutates truth directly
  - it may generate *safe-scope* patch proposals (ops/ui) via autopatch
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from aurion_core.canonical_json import canonical_dumps


@dataclass(frozen=True)
class BacklogFinding:
    kind: str
    severity: str  # HARD|SOFT
    scope: str     # truth|ops|ui
    message: str
    payload: Dict[str, Any]
    acceptance_tests: List[str]


def _read_json(path: Path) -> Dict[str, Any]:
    from .errors import ContractError
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    except OSError as exc:
        raise ContractError(f"cannot read json: {path}") from exc
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ContractError(f"invalid json: {path}") from exc


def scan_ops_reports(workdir: Path) -> List[BacklogFinding]:
    """Scan known ops reports and convert them into backlog findings."""
    ops = workdir / "ops"
    findings: List[BacklogFinding] = []

    def _add(id_: str, severity: str, scope: str, message: str, payload: Dict[str, Any], acceptance_tests: List[str]) -> None:
        findings.append(BacklogFinding(kind=str(id_), severity=str(severity), scope=str(scope), message=str(message), payload=payload, acceptance_tests=acceptance_tests))

    # release gate
    rg = ops / "release_gate_report.json"
    if rg.exists():
        rep = _read_json(rg)
        if rep and rep.get("ok") is False:
            _add(
                "RELEASE_GATE_FAIL",
                "HARD",
                "ops",
                str(rep.get("reason") or "release gate failed"),
                {"report": "ops/release_gate_report.json", "details": rep},
                ["tools/release_gate.py"],
            )

    # economy invariants (legacy report)
    inv = ops / "economy_invariants_report.json"
    if inv.exists():
        rep = _read_json(inv)
        if rep and rep.get("ok") is False:
            _add(
                "INV_GAME_ECONOMY",
                "HARD",
                "game",
                "economy invariants failed",
                {"report": "ops/economy_invariants_report.json", "details": rep},
                ["tools/economy_invariants.py"],
            )

    # central invariant report
    invr = ops / "invariant_report.json"
    if invr.exists():
        rep = _read_json(invr)
        viol = (rep.get("violations") or {}) if isinstance(rep, dict) else {}
        for v in (viol.get("hard") or []):
            vid = str(v.get("id") or "INV_HARD")
            scope = "truth" if vid.startswith("INV_TRUTH_") else ("studio" if vid.startswith("INV_STUDIO_") else "game")
            _add(
                vid,
                "HARD",
                scope,
                str(v.get("reason") or "hard invariant failed"),
                {"report": "ops/invariant_report.json", "violation": v},
                ["tools/invariant_runner.py"],
            )
        for v in (viol.get("soft") or []):
            vid = str(v.get("id") or "INV_SOFT")
            scope = "truth" if vid.startswith("INV_TRUTH_") else ("studio" if vid.startswith("INV_STUDIO_") else "game")
            _add(
                vid,
                "SOFT",
                scope,
                str(v.get("reason") or "soft invariant warning"),
                {"report": "ops/invariant_report.json", "violation": v},
                ["tools/invariant_runner.py"],
            )

    return findings


def _deterministic_id(prefix: str, finding: BacklogFinding) -> str:
    material = {
        "prefix": prefix,
        "kind": finding.kind,
        "severity": finding.severity,
        "scope": finding.scope,
        "message": finding.message,
        "payload": finding.payload,
    }
    # 12 hex is enough, deterministic, human-friendly
    import hashlib

    h = hashlib.sha256(canonical_dumps(material).encode("utf-8")).hexdigest()[:12]
    return f"{prefix}_{finding.kind}_{h}".replace(" ", "_")


def write_backlog_items(workdir: Path, findings: Iterable[BacklogFinding]) -> List[Path]:
    """Write backlog items for findings that aren't already present."""
    out: List[Path] = []
    items_dir = workdir / "backlog" / "items"
    items_dir.mkdir(parents=True, exist_ok=True)

    existing = {p.stem for p in sorted(items_dir.glob("*.json"), key=lambda _p: _p.as_posix())}
    for f in findings:
        bid = _deterministic_id("BL", f)
        if bid in existing:
            continue

        auto_plan = "manual_review"
        if f.scope in {"ops", "ui"}:
            auto_plan = "auto_patch"
        # Schema law failures can be auto-proposed as schema patch (still needs approval)
        if f.kind == "INV_TRUTH_SCHEMA":
            auto_plan = "auto_schema_patch"
        # Canonical truth formatting failures can be auto-proposed as truth patches (still needs approval)
        if f.kind in {"INV_TRUTH_CANONICAL_JSON", "INV_TRUTH_JSONL_CANONICAL"}:
            auto_plan = "auto_truth_canonical_patch"
        # Ops policy completeness can be auto-fixed as ops patch
        if f.kind == "INV_OPS_POLICY_FIELDS":
            auto_plan = "auto_ops_policy_patch"

        # Conservative self-development: for SOFT findings outside ops/ui,
        # generate a *test proposal* patch. These patches never touch truth;
        # they only write ops artifacts that describe suggested acceptance tests
        # for humans to add into the repo.
        if auto_plan == "manual_review" and f.severity == "SOFT":
            auto_plan = "auto_test_patch"

        rec = {
            "schema": "backlog_item_v1",
            "id": bid,
            "severity": f.severity,
            "scope": f.scope,
            "trigger": f.kind,
            "message": f.message,
            "acceptance_tests": f.acceptance_tests,
            "auto_plan": auto_plan,
            "dependencies": [],
            "payload": f.payload,
        }
        p = items_dir / f"{bid}.json"
        p.write_text(canonical_dumps(rec) + "\n", encoding="utf-8")
        out.append(p)
    return out
