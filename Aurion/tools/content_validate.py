"""Content validation tool (Phase C).

Validates repo content JSON files under game/content/ for:
 - JSON parseability
 - presence of minimal required keys
 - basic shape checks for known content families

This is offline/read-only and deterministic.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Tuple


@dataclass
class Issue:
    path: str
    level: str  # ERROR | WARN
    message: str


def _load_json(p: Path) -> Any:
    return json.loads(p.read_text(encoding="utf-8"))


def _check_battle_tactics(doc: Any, path: str) -> List[Issue]:
    issues: List[Issue] = []
    if not isinstance(doc, dict):
        return [Issue(path, "ERROR", "root must be object")]
    tacs = doc.get("tactics")
    if not isinstance(tacs, dict) or not tacs:
        issues.append(Issue(path, "ERROR", "tactics must be non-empty object"))
        return issues
    for tid, t in tacs.items():
        if not isinstance(t, dict):
            issues.append(Issue(path, "ERROR", f"tactic {tid} must be object"))
            continue
        pm = t.get("phase_mods")
        if not isinstance(pm, dict):
            issues.append(Issue(path, "ERROR", f"tactic {tid}.phase_mods missing"))
            continue
        for phase in ("approach", "clash", "morale"):
            if phase not in pm:
                issues.append(Issue(path, "WARN", f"tactic {tid} missing phase {phase}"))
    return issues


def _check_npc_camps(doc: Any, path: str) -> List[Issue]:
    issues: List[Issue] = []
    if not isinstance(doc, dict):
        return [Issue(path, "ERROR", "root must be object")]
    tiers = doc.get("tiers")
    if not isinstance(tiers, dict) or not tiers:
        return [Issue(path, "ERROR", "tiers must be non-empty object")]
    for k, t in tiers.items():
        if not isinstance(t, dict):
            issues.append(Issue(path, "ERROR", f"tier {k} must be object"))
            continue
        vars_ = t.get("variants")
        if not isinstance(vars_, list) or not vars_:
            issues.append(Issue(path, "ERROR", f"tier {k}.variants must be non-empty list"))
            continue
        for v in vars_:
            if not isinstance(v, dict) or not v.get("id"):
                issues.append(Issue(path, "ERROR", f"tier {k} variant missing id"))
    return issues



def _check_open_beta_quests(doc: Any, path: str) -> List[Issue]:
    issues: List[Issue] = []
    if not isinstance(doc, dict):
        return [Issue(path, "ERROR", "root must be object")]
    ql = doc.get("questlines")
    if not isinstance(ql, dict) or not ql:
        issues.append(Issue(path, "ERROR", "questlines must be non-empty object"))
        return issues
    for qlid, qline in ql.items():
        if not isinstance(qline, dict):
            issues.append(Issue(path, "ERROR", f"questline {qlid} must be object"))
            continue
        qs = qline.get("quests")
        if not isinstance(qs, list) or not qs:
            issues.append(Issue(path, "ERROR", f"questline {qlid}.quests must be non-empty list"))
            continue
        for q in qs:
            if not isinstance(q, dict):
                issues.append(Issue(path, "ERROR", f"quest must be object in {qlid}"))
                continue
            qid = q.get("id")
            if not isinstance(qid, str) or not qid:
                issues.append(Issue(path, "ERROR", f"quest id missing in {qlid}"))
            cw = q.get("complete_when")
            if not isinstance(cw, dict) or not isinstance(cw.get("type"), str):
                issues.append(Issue(path, "ERROR", f"{qid}: complete_when.type required"))
            rw = q.get("reward")
            if rw is not None and not isinstance(rw, dict):
                issues.append(Issue(path, "ERROR", f"{qid}: reward must be object"))
    return issues

def validate_content(repo_root: Path) -> Tuple[List[Issue], Dict[str, int]]:
    issues: List[Issue] = []
    stats: Dict[str, int] = {"files": 0, "errors": 0, "warns": 0}
    content_root = repo_root / "game" / "content"
    if not content_root.exists():
        return [Issue(str(content_root), "ERROR", "missing game/content")], stats

    for p in sorted(content_root.rglob("*.json")):
        rel = str(p.relative_to(repo_root)).replace("\\", "/")
        stats["files"] += 1
        try:
            doc = _load_json(p)
        except (OSError, UnicodeDecodeError, ValueError, TypeError) as e:
            issues.append(Issue(rel, "ERROR", f"invalid JSON: {e}"))
            continue

        # Minimal required key: version or schema
        if isinstance(doc, dict):
            if "version" not in doc and "schema" not in doc:
                issues.append(Issue(rel, "WARN", "missing 'version' or 'schema'"))
        else:
            issues.append(Issue(rel, "WARN", "root is not an object"))

        # Family-specific checks
        if rel.endswith("game/content/battle/tactics_v1.json"):
            issues.extend(_check_battle_tactics(doc, rel))
        if rel.endswith("game/content/npc/npc_camps_v1.json"):
            issues.extend(_check_npc_camps(doc, rel))

        if rel.endswith("game/content/quests/open_beta_quests_v1.json"):
            issues.extend(_check_open_beta_quests(doc, rel))

    for it in issues:
        if it.level == "ERROR":
            stats["errors"] += 1
        else:
            stats["warns"] += 1
    return issues, stats


def main(argv: List[str]) -> int:
    repo_root = Path(argv[1]).resolve() if len(argv) > 1 else Path(__file__).resolve().parents[1]
    issues, stats = validate_content(repo_root)
    print(f"content_validate: files={stats['files']} errors={stats['errors']} warns={stats['warns']}")
    for it in issues:
        print(f"[{it.level}] {it.path}: {it.message}")
    return 1 if stats["errors"] > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
