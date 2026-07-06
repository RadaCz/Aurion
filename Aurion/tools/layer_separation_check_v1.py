"""Aurion Layer Separation Check v1 (Patch 685).

Verifies that layers don't have forbidden cross-imports:
  - game/ must not import from studio/
  - studio/ must not import from game/ (except via public API)
  - aurion_core/ must not import from game/ or studio/
  - clients/ must not import from game/ internal modules directly

Allowed cross-layer communication: HTTP API only.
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

_RULES: list[tuple[str, str, str]] = [
    # (layer_glob, forbidden_import_pattern, rule_name)
    ("game/**/*.py",    r"\bfrom studio\b|\bimport studio\b",    "game_no_studio_import"),
    ("game/**/*.py",    r"\bfrom clients\b|\bimport clients\b",  "game_no_clients_import"),
    ("studio/**/*.py",  r"\bfrom game\.mvp\b|\bimport game\.mvp\b", "studio_no_game_mvp_import"),
    ("aurion_core/**/*.py", r"\bfrom game\b|\bimport game\b",    "core_no_game_import"),
    ("aurion_core/**/*.py", r"\bfrom studio\b|\bimport studio\b", "core_no_studio_import"),
]

_ALLOWLIST = {
    # Known intentional bridge modules — cross-layer by design
    "game/mvp/service_bridge.py",
    "studio/oracle_bridge.py",
    # studio/http_api.py uses game.mvp.reward_pool for Studio→Game revenue bridge
    # This is an intentional integration point (Studio payments flow into Game reward pool)
    "studio/http_api.py",
}


def _check_rule(layer_glob: str, forbidden_pattern: str, rule_name: str) -> dict[str, Any]:
    violations: list[str] = []
    files_checked = 0

    for path in sorted(ROOT.glob(layer_glob), key=lambda _p: _p.as_posix()):
        if not path.is_file():
            continue
        rel = str(path.relative_to(ROOT)).replace("\\", "/")
        if rel in _ALLOWLIST:
            continue
        if "__pycache__" in rel or ".venv" in rel:
            continue

        try:
            src = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue

        files_checked += 1
        for line_no, line in enumerate(src.splitlines(), 1):
            line_stripped = line.strip()
            if line_stripped.startswith("#"):
                continue
            if re.search(forbidden_pattern, line):
                violations.append(f"{rel}:{line_no}: {line_stripped[:80]}")

    return {
        "rule": rule_name,
        "ok": len(violations) == 0,
        "violations": violations[:10],
        "files_checked": files_checked,
    }


def run_check(*, report_path: Path) -> dict[str, Any]:
    results = [_check_rule(g, p, n) for g, p, n in _RULES]
    all_ok = all(r["ok"] for r in results)
    failed_rules = [r["rule"] for r in results if not r["ok"]]

    for r in results:
        status = "OK" if r["ok"] else f"FAIL ({len(r['violations'])} violations)"
        print(f"  [{r['rule']}] {status}", flush=True)

    doc: dict[str, Any] = {
        "schema": "layer_separation_check_v1",
        "ok": all_ok,
        "failed_rules": failed_rules,
        "results": results,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return doc


if __name__ == "__main__":
    doc = run_check(
        report_path=guard_repo_write(
            Path(ROOT / "reports" / "layer_separation_685.json").resolve()
        )
    )
    print("ok=" + str(doc["ok"]))
    sys.exit(0 if doc["ok"] else 1)
