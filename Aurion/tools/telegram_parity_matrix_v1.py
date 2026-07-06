"""Aurion Telegram Parity Matrix v1 (Patch 769).

Feature-by-feature parity between the Game web UI and the Telegram mini app, so
Telegram is not left behind as the MVP client. For each feature it records
whether the surface is present in web, in telegram, and a verdict.

Static scan; no engine change.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

_WEB = ROOT / "clients" / "game_api" / "web_ui" / "index.html"
_TG = ROOT / "clients" / "telegram_mini_app" / "static" / "index.html"

# feature -> token that should appear in both UIs
_FEATURES = [
    ("profile", "profile"),
    ("village", "village"),
    ("map", "map"),
    ("last_action_report", "lastActionReport"),
    ("export_proof", "exportProof"),
    ("mafia", "mafia"),
]


def run_matrix(*, report_path: Path) -> dict[str, Any]:
    web = _WEB.read_text(encoding="utf-8") if _WEB.exists() else ""
    tg = _TG.read_text(encoding="utf-8") if _TG.exists() else ""

    rows: list[dict[str, Any]] = []
    for feature, token in _FEATURES:
        in_web = token in web
        in_tg = token in tg
        verdict = "parity" if (in_web and in_tg) else ("web_only" if in_web else ("telegram_only" if in_tg else "missing"))
        rows.append({"feature": feature, "web": in_web, "telegram": in_tg, "verdict": verdict})

    parity_count = sum(1 for r in rows if r["verdict"] == "parity")
    gaps = [r["feature"] for r in rows if r["verdict"] != "parity"]
    all_parity = len(gaps) == 0

    doc: dict[str, Any] = {
        "schema": "telegram_parity_matrix_v1",
        "ok": all_parity,
        "verdict": "TELEGRAM_PARITY_PASS" if all_parity else "TELEGRAM_PARITY_GAPS",
        "parity": parity_count,
        "total": len(rows),
        "gaps": gaps,
        "rows": rows,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")

    for r in rows:
        print(f"  {r['feature']:20s} web={r['web']!s:5s} tg={r['telegram']!s:5s} -> {r['verdict']}", flush=True)
    print(f"  parity {parity_count}/{len(rows)}", flush=True)
    return doc


if __name__ == "__main__":
    doc = run_matrix(
        report_path=guard_repo_write(Path(ROOT / "reports" / "telegram_parity_matrix_769.json").resolve())
    )
    print(f"[769] ok={doc['ok']} gaps={doc['gaps']}")
    sys.exit(0 if doc["ok"] else 1)
