from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

from aurion_core.canonical_json import canonical_dumps


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Export deterministic Game onboarding smoke report")
    p.add_argument("--work-root", required=True, help="Work root (writes reports/game_onboarding_smoke.json)")
    return p.parse_args()


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def export_game_onboarding_smoke(*, repo_root: Path, work_root: Path) -> Path:
    """Write reports/game_onboarding_smoke.json deterministically.

    V1: minimal deterministic evidence that a 60-second loop is present.
    This collector avoids running the full game server.
    """

    # Evidence: API endpoints exist + UI markers exist.
    api_service = repo_root / "clients" / "game_api" / "service.py"
    api_text = _read_text(api_service)

    endpoints = [
        "/api/game/beta/start",
        "/api/game/register",
        "/api/game/tutorial",
        "/api/game/command",
    ]
    missing_endpoints: List[str] = []
    for ep in endpoints:
        if ep not in api_text:
            missing_endpoints.append(ep)

    ui_game = repo_root / "clients" / "game_api" / "web_ui" / "ui" / "ui_core_impl.js"
    ui_text = _read_text(ui_game)

    ui_markers = ["onboarding", "map", "village", "quest"]
    missing_ui: List[str] = []
    for m in ui_markers:
        if m not in ui_text:
            missing_ui.append(m)

    ok = (len(missing_endpoints) == 0) and (len(missing_ui) == 0)
    report: Dict[str, Any] = {
        "schema": "game_onboarding_smoke_v1",
        "ok": bool(ok),
        "reason": "" if bool(ok) else "missing_onboarding_evidence",
        "onboarding_60s_ok": bool(ok),
        "missing_endpoints": sorted(missing_endpoints),
        "missing_ui_markers": sorted(missing_ui),
    }

    reports_dir = work_root / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    out = reports_dir / "game_onboarding_smoke.json"
    out.write_text(canonical_dumps(report), encoding="utf-8")
    return out


def main() -> int:
    args = _parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    work_root = Path(args.work_root).resolve()
    export_game_onboarding_smoke(repo_root=repo_root, work_root=work_root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
