"""Village upgrade contract proof (ship gate).

Checks that the Travian-like village upgrade loop is wired:
- command spec exists
- tick_runner has handler and job processor hook
- reasons codes exist
- contract has village_rules

This tool is deterministic and read-only except for writing its own report.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List

from aurion_core.canonical_json import canonical_dumps


@dataclass(frozen=True)
class Violation:
    code: str
    detail: str


def _read_json(p: Path) -> Any:
    return json.loads(p.read_text(encoding="utf-8"))


def export_village_upgrade_contract_proof(*, work_root: str, repo_root: str) -> Dict[str, Any]:
    work_p = Path(work_root)
    repo_p = Path(repo_root)

    violations: List[Violation] = []

    # command spec
    cmd_p = repo_p / "game" / "mvp" / "commands.py"
    if not cmd_p.is_file():
        violations.append(Violation("missing_commands_py", "game/mvp/commands.py not found"))
    else:
        txt = cmd_p.read_text(encoding="utf-8")
        if "VILLAGE_UPGRADE_START" not in txt:
            violations.append(Violation("missing_command_spec", "VILLAGE_UPGRADE_START is not present in commands.py"))

    # tick_runner wiring
    tr_p = repo_p / "game" / "mvp" / "tick_runner.py"
    if not tr_p.is_file():
        violations.append(Violation("missing_tick_runner", "game/mvp/tick_runner.py not found"))
    else:
        txt = tr_p.read_text(encoding="utf-8")
        if 'ctype == "VILLAGE_UPGRADE_START"' not in txt:
            violations.append(Violation("missing_handler", "tick_runner lacks VILLAGE_UPGRADE_START handler"))
        if "_process_village_upgrade_jobs(" not in txt:
            violations.append(Violation("missing_job_processor", "tick_runner lacks _process_village_upgrade_jobs"))

    # reasons
    reasons_p = repo_p / "game" / "content" / "ui" / "reasons_v1.json"
    required_reasons = [
        "missing_village_id",
        "missing_building_id",
        "village_upgrade_bad_payload",
        "no_village",
        "village_not_owned",
        "village_upgrade_already_in_progress",
        "building_unknown",
        "building_max_level_reached",
        "not_enough_resources",
    ]
    if not reasons_p.is_file():
        violations.append(Violation("missing_reasons", "reasons_v1.json not found"))
    else:
        try:
            robj = _read_json(reasons_p)
        except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError) as e:
            violations.append(Violation("reasons_parse_failed", str(e)))
            robj = {}
        rmap = robj.get("reasons") if isinstance(robj, dict) else None
        if not isinstance(rmap, dict):
            violations.append(Violation("reasons_invalid", "reasons_v1.json missing reasons dict"))
        else:
            for k in required_reasons:
                if k not in rmap:
                    violations.append(Violation("reason_missing", f"missing reason code: {k}"))

    # contract
    contract_p = repo_p / "game" / "contracts" / "game_contract_v0.json"
    if not contract_p.is_file():
        violations.append(Violation("missing_contract", "game contract not found"))
    else:
        try:
            cobj = _read_json(contract_p)
        except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError) as e:
            violations.append(Violation("contract_parse_failed", str(e)))
            cobj = {}
        vr = cobj.get("village_rules") if isinstance(cobj, dict) else None
        if not isinstance(vr, dict):
            violations.append(Violation("missing_village_rules", "contract missing village_rules"))
        else:
            if "max_building_level" not in vr:
                violations.append(Violation("missing_max_building_level", "village_rules.max_building_level missing"))
            if "upgrade_cost_by_building_level" not in vr:
                violations.append(Violation("missing_upgrade_costs", "village_rules.upgrade_cost_by_building_level missing"))
            if "upgrade_duration_ticks_by_building" not in vr and "default_upgrade_duration_ticks" not in vr:
                violations.append(Violation("missing_upgrade_durations", "village_rules missing durations"))

    ok = len(violations) == 0
    rep: Dict[str, Any] = {
        "schema": "village_upgrade_contract_proof_v1",
        "ok": bool(ok),
        "violations_total": int(len(violations)),
        "violations": [v.__dict__ for v in violations],
    }

    out = work_p / "reports" / "village_upgrade_contract_proof.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(canonical_dumps(rep) + "\n", encoding="utf-8")
    return rep
