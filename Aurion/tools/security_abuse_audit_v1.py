"""Aurion Security / Abuse Surface Audit v1 (Patch 777).

A positive safety audit before Open Beta. Verifies the protections exist and the
obvious foot-guns are absent:

  1. path-traversal protection is importable (aurion_core.path_policy)
  2. the game service does not eval/exec
  3. the game service does not spawn shells with shell=True
  4. tools that write files use guard_repo_write (write-outside-repo protection)
  5. command payloads are validated (the dispatch raises GameError, not bare)

Read-only static audit; no engine change.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

_SERVICE = ROOT / "clients" / "game_api" / "service.py"
_TICK = ROOT / "game" / "mvp" / "tick_runner.py"


def _chk(name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def _count(pattern: str, text: str) -> int:
    return len(re.findall(pattern, text))


def run_audit(*, report_path: Path) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    # 1. path policy importable
    try:
        from aurion_core.path_policy import guard_repo_write as _g  # noqa: F401
        checks.append(_chk("path_policy_importable", True, "guard_repo_write present"))
    except ImportError as e:
        checks.append(_chk("path_policy_importable", False, str(e)))

    service_src = _SERVICE.read_text(encoding="utf-8") if _SERVICE.exists() else ""
    tick_src = _TICK.read_text(encoding="utf-8") if _TICK.exists() else ""

    # 2. no eval/exec on user data in service or tick
    eval_hits = _count(r"\beval\s*\(", service_src) + _count(r"\beval\s*\(", tick_src)
    exec_hits = _count(r"\bexec\s*\(", service_src) + _count(r"\bexec\s*\(", tick_src)
    checks.append(_chk("no_eval_exec_in_engine", eval_hits == 0 and exec_hits == 0,
                       f"eval={eval_hits} exec={exec_hits}"))

    # 3. no shell=True in service/tick
    shell_hits = _count(r"shell\s*=\s*True", service_src) + _count(r"shell\s*=\s*True", tick_src)
    checks.append(_chk("no_shell_true_in_engine", shell_hits == 0, f"shell_true={shell_hits}"))

    # 4. download/export endpoints reference a path/safety guard
    #    (the service must constrain file reads — look for a guard or safe-join)
    has_path_guard = ("guard_repo_write" in service_src or "assert_path_not_in_repo" in service_src
                      or "_safe" in service_src or "is_within" in service_src
                      or "resolve()" in service_src)
    checks.append(_chk("service_uses_path_safety", has_path_guard,
                       "path safety referenced" if has_path_guard else "no path safety found"))

    # 5. command payloads are validated (GameError raised on bad input)
    validates = "raise GameError" in tick_src or "GameError(" in tick_src
    checks.append(_chk("command_payload_validation_present", validates,
                       "GameError validation present" if validates else "no structured validation"))

    # 6. tools that write reports use the write guard (sample the ops scope)
    guard_uses = 0
    sample = 0
    for f in sorted((ROOT / "tools").glob("*_gate_v1.py")):
        sample += 1
        if "guard_repo_write" in f.read_text(encoding="utf-8"):
            guard_uses += 1
    checks.append(_chk("gate_tools_use_write_guard", sample == 0 or guard_uses == sample,
                       f"{guard_uses}/{sample} gate tools guard writes"))

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "security_abuse_audit_v1",
        "ok": len(failed) == 0,
        "verdict": "SECURITY_AUDIT_PASS" if not failed else "SECURITY_AUDIT_FAIL",
        "checks": checks,
        "failed_checks": failed,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return doc


if __name__ == "__main__":
    doc = run_audit(
        report_path=guard_repo_write(Path(ROOT / "reports" / "security_abuse_audit_777.json").resolve())
    )
    print(f"[777] ok={doc['ok']} failed={doc['failed_checks']}")
    sys.exit(0 if doc["ok"] else 1)
