#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Play UI layout audit — DOM/style contract for Travian-feel gates (v706.1)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def run_play_ui_audit(*, workdir: Path | None = None) -> Dict[str, Any]:  # noqa: ARG001
    checks: List[Dict[str, Any]] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": str(detail)})

    shell = _read("js/shell.js")
    village = _read("js/village.js")
    world = _read("js/world.js")
    next_js = _read("js/next_action_chip.js")
    css_ui = _read("play-travian-ui.css")
    css_shell = _read("aurion-shell.css")

    check("victory_truth_from_feed", 'String(f.combat_outcome.verdict||"")==="Victory"' in shell, "RAID_RESULT Victory only")
    check("no_victory_on_defeat", "phaseTransition" not in shell, "no phaseTransition shortcut")
    check("victory_hides_competing_cta", "travianEdgePanel" in shell and "prevDisplay" in shell and "taskmasterDock" in shell, "victory hides the edge CTA panel")
    # v718: the Fields/Village toggle is retired — the merged scene replaced it.
    check("view_toggle_compact", 'el("div","village-view-dock")' not in village and "renderMergedVillageView" in village, "toggle retired, merged scene present")
    check("map_skeleton", "renderMapSkeleton" in world, "skeleton grid on load")
    check("single_build_queue_css", css_shell.count("body.game-play #buildQueueDock{") == 1, "one buildQueueDock rule")
    check("overlay_blocks_chip", "hasBlockingOverlay" in next_js and "map-bottom-sheet" in next_js, "chip defers to overlay")
    check("victory_hides_dock", "#aurionDock" in css_ui and "victory-active" in css_ui, "bottom nav hidden on victory")

    failed = [c["name"] for c in checks if not c["ok"]]
    doc = {
        "verdict": "PLAY_UI_AUDIT_PASS" if not failed else "PLAY_UI_AUDIT_FAIL",
        "failed_checks": failed,
        "checks": checks,
    }
    out = ROOT / "reports" / "play_ui_screenshot_audit_v1.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=False), encoding="utf-8")
    return doc


if __name__ == "__main__":
    print(json.dumps(run_play_ui_audit(), indent=2, sort_keys=True, ensure_ascii=False))
