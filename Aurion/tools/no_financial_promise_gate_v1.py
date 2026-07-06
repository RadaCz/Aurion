"""Aurion No-Financial-Promise Gate v1 (Patch 779).

P2E / DAO surfaces are sensitive. Public-facing copy must NOT promise profit,
income, investment returns, guaranteed rewards, or token gains. This gate scans
the user-facing surfaces (portal, studio UI, public docs) for forbidden promise
phrases and confirms a disclaimer is present.

Forbidden are *promises*, not disclaimers: "no real payments" / "no economy" are
fine (they are negations). The scan targets affirmative promise phrases.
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

_SURFACES = [
    ROOT / "aurion_web" / "index.html",
    ROOT / "studio" / "ui" / "products.html",
    ROOT / "studio" / "ui" / "index.html",
    ROOT / "FRIEND_TESTER_GUIDE.md",
    ROOT / "reports" / "KNOWN_LIMITATIONS_ALPHA.md",
]

# Affirmative financial-promise phrases (case-insensitive). Each is a regex that
# matches a *promise*, not a negation.
_FORBIDDEN = [
    r"guaranteed\s+(profit|return|income|reward)",
    r"earn\s+(money|cash|passive\s+income)",
    r"investment\s+(return|opportunity|guaranteed)",
    r"\bprofit\s+guaranteed\b",
    r"get\s+rich",
    r"double\s+your\s+(money|investment|tokens?)",
    r"guaranteed\s+token\s+gain",
    r"passive\s+income",
]


def _chk(name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def run_gate(*, report_path: Path) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    all_hits: list[str] = []

    for surface in _SURFACES:
        if not surface.exists():
            continue
        text = surface.read_text(encoding="utf-8")
        hits: list[str] = []
        for pat in _FORBIDDEN:
            for m in re.finditer(pat, text, re.IGNORECASE):
                hits.append(f"{surface.name}: {m.group(0)!r}")
        ok = len(hits) == 0
        checks.append(_chk(f"{surface.stem}_no_financial_promise", ok,
                            "clean" if ok else f"hits={hits[:5]}"))
        all_hits.extend(hits)

    # a disclaimer must exist somewhere user-facing
    disclaimer = False
    for surface in _SURFACES:
        if surface.exists():
            t = surface.read_text(encoding="utf-8").lower()
            if "no real economy" in t or "no real payments" in t or "no public launch" in t \
               or "no production payments" in t:
                disclaimer = True
                break
    checks.append(_chk("disclaimer_present", disclaimer,
                       "found a no-economy/no-payments/no-launch disclaimer" if disclaimer
                       else "no disclaimer found"))

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "no_financial_promise_gate_v1",
        "ok": len(failed) == 0,
        "verdict": "NO_FINANCIAL_PROMISE_PASS" if not failed else "NO_FINANCIAL_PROMISE_FAIL",
        "total_hits": len(all_hits),
        "hits": all_hits[:20],
        "checks": checks,
        "failed_checks": failed,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return doc


if __name__ == "__main__":
    doc = run_gate(
        report_path=guard_repo_write(Path(ROOT / "reports" / "no_financial_promise_779.json").resolve())
    )
    print(f"[779] ok={doc['ok']} hits={doc['hits']}")
    sys.exit(0 if doc["ok"] else 1)
