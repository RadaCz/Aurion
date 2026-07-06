"""tools.research_contract_proof

Research Contract Proof (V1)

Purpose
-------
Ship-hardening for the player-facing Research loop:
  - RESEARCH_START (existing)
  - RESEARCH_CLAIM (new)

This proof is deterministic and shallow:
  - no engine execution
  - static checks + allowlists

Checks
------
1) Command specs exist in game/mvp/commands.py
2) Tick runner handles the command types in game/mvp/tick_runner.py
3) UI reasons catalog contains reject codes used by the handlers

Output
------
reports/research_contract_proof.json (schema research_contract_proof_v1)

Fail-closed: if any file cannot be read/parsed, proof ok=false with explicit issues.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from aurion_core.canonical_json import canonical_dumps


SCHEMA = "research_contract_proof_v1"

_REQUIRED_COMMAND_TYPES: Set[str] = {
    "RESEARCH_START",
    "RESEARCH_CLAIM",
}

_REQUIRED_REASON_CODES: Set[str] = {
    # RESEARCH_START
    "research_missing_workdir",
    "missing_tech_id",
    "unknown_tech",
    "missing_prereq",
    "research_busy",

    # RESEARCH_CLAIM
    "research_claim_missing_workdir",
    "research_claim_missing_tech_id",
    "research_claim_unknown_tech",
    "research_claim_not_completed",
}


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _read_text(p: Path) -> Optional[str]:
    try:
        return p.read_text(encoding="utf-8")
    except (OSError, ValueError, TypeError, UnicodeDecodeError):
        return None


def _read_json(p: Path) -> Optional[Any]:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
        return None


def export_research_contract_proof(*, work_root: Path) -> Dict[str, Any]:
    repo_root = _repo_root()
    work_root = Path(work_root)

    issues: List[Dict[str, Any]] = []

    # 1) commands.py specs
    commands_p = repo_root / "game" / "mvp" / "commands.py"
    commands_src = _read_text(commands_p)
    if commands_src is None:
        issues.append({"code": "commands_missing", "path": str(commands_p)})
    else:
        for ct in sorted(_REQUIRED_COMMAND_TYPES):
            if f'"{ct}"' not in commands_src:
                issues.append({"code": "command_spec_missing", "command_type": ct})

    # 2) tick_runner handlers
    tick_p = repo_root / "game" / "mvp" / "tick_runner.py"
    tick_src = _read_text(tick_p)
    if tick_src is None:
        issues.append({"code": "tick_runner_missing", "path": str(tick_p)})
    else:
        for ct in sorted(_REQUIRED_COMMAND_TYPES):
            if f'ctype == "{ct}"' not in tick_src:
                issues.append({"code": "tick_handler_missing", "command_type": ct})

    # 3) reasons catalog
    reasons_p = repo_root / "game" / "content" / "ui" / "reasons_v1.json"
    rdoc = _read_json(reasons_p)
    reasons_map: Dict[str, str] = {}
    if isinstance(rdoc, dict):
        if isinstance(rdoc.get("items"), dict):
            reasons_map = {str(k): str(v) for k, v in (rdoc.get("items") or {}).items()}
        elif isinstance(rdoc.get("reasons"), dict):
            reasons_map = {str(k): str(v) for k, v in (rdoc.get("reasons") or {}).items()}
        else:
            if "schema" not in rdoc:
                reasons_map = {str(k): str(v) for k, v in rdoc.items()}

    if not reasons_map:
        issues.append({"code": "reasons_load_failed", "path": str(reasons_p)})
    else:
        missing = [c for c in sorted(_REQUIRED_REASON_CODES) if c not in reasons_map]
        if missing:
            issues.append({"code": "reasons_missing_codes", "missing": missing})

    out = {
        "schema": SCHEMA,
        "ok": len(issues) == 0,
        "issues": issues,
        "required": {
            "command_types": sorted(_REQUIRED_COMMAND_TYPES),
            "reason_codes": sorted(_REQUIRED_REASON_CODES),
        },
    }

    out_p = work_root / "reports" / "research_contract_proof.json"
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(canonical_dumps(out) + "\n", encoding="utf-8")
    return out


def main(argv: Optional[List[str]] = None) -> int:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--work-root", required=True)
    args = ap.parse_args(argv)
    export_research_contract_proof(work_root=Path(args.work_root))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
