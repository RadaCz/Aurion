"""Aurion Unified Product Alpha Gate v1 (Patch 760).

The whole organism in one gate: Game + Studio + Portal/Cockpit. Aggregates the
phase gates and the portal integrity checks so a single command tells you the
unified product is alpha-ready.

Steps:
  - Game Alpha Depth Gate (730)
  - Studio Alpha Gate (745)
  - Cockpit adapter (681): all layers OK
  - Proof registry (683): runs
  - Portal no-dead-link gate (755)
  - Portal known-limitations sync (758): portal panel + KNOWN_LIMITATIONS doc agree
  - Alpha build metadata (752): writes

Prints UNIFIED_PRODUCT_ALPHA_PASS or UNIFIED_PRODUCT_ALPHA_FAIL.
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


def _step(name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def _known_limitations_sync() -> tuple[bool, str]:
    """Portal limitations panel and the canonical doc must agree on core systems."""
    portal = (ROOT / "aurion_web" / "index.html").read_text(encoding="utf-8")
    doc_path = ROOT / "reports" / "KNOWN_LIMITATIONS_ALPHA.md"
    if 'id="limitationsSection"' not in portal:
        return False, "portal missing limitationsSection"
    if not doc_path.exists():
        return False, "KNOWN_LIMITATIONS_ALPHA.md missing"
    doc = doc_path.read_text(encoding="utf-8").lower()
    portal_l = portal.lower()
    for kw in ("pvp", "dao", "studio", "telegram"):
        if kw not in doc or kw not in portal_l:
            return False, f"{kw} not in both portal and doc"
    if "no public launch" not in doc:
        return False, "doc missing 'no public launch'"
    return True, "portal + doc agree on pvp/dao/studio/telegram + no public launch"


def run_gate(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    workdir.mkdir(parents=True, exist_ok=True)
    steps: list[dict[str, Any]] = []

    # Game Alpha Depth Gate (730)
    try:
        from tools.game_alpha_depth_gate_v1 import run_gate as game_gate
        g = game_gate(workdir=workdir / "game", report_path=workdir / "game.json")
        steps.append(_step("game_alpha_depth_730", bool(g.get("ok")), str(g.get("verdict"))))
    except (ImportError, OSError, KeyError, TypeError, ValueError, RuntimeError) as e:
        steps.append(_step("game_alpha_depth_730", False, str(e)))

    # Studio Alpha Gate (745)
    try:
        from tools.studio_alpha_gate_v1 import run_gate as studio_gate
        s = studio_gate(workdir=workdir / "studio", report_path=workdir / "studio.json")
        steps.append(_step("studio_alpha_745", bool(s.get("ok")), str(s.get("verdict"))))
    except (ImportError, OSError, KeyError, TypeError, ValueError, RuntimeError) as e:
        steps.append(_step("studio_alpha_745", False, str(e)))

    # Cockpit adapter (681)
    try:
        from tools.cockpit_adapter_v1 import run_adapter
        c = run_adapter(report_path=workdir / "cockpit.json")
        steps.append(_step("cockpit_all_layers_681", bool(c.get("ok")),
                           f"game={c['game']['ok']} studio={c['studio']['ok']} portal={c['portal']['ok']}"))
    except (ImportError, OSError, KeyError, TypeError, ValueError, RuntimeError) as e:
        steps.append(_step("cockpit_all_layers_681", False, str(e)))

    # Proof registry (683)
    try:
        from tools.proof_registry_v1 import run_registry
        r = run_registry(report_path=workdir / "registry.json")
        steps.append(_step("proof_registry_683", True, f"files={r['total_files']}"))
    except (ImportError, OSError, KeyError, TypeError, ValueError) as e:
        steps.append(_step("proof_registry_683", False, str(e)))

    # Portal no-dead-link (755)
    try:
        from tools.portal_no_dead_link_gate_v1 import run_gate as link_gate
        l = link_gate(report_path=workdir / "links.json")
        steps.append(_step("portal_no_dead_links_755", bool(l.get("ok")),
                           f"checked={l.get('links_checked')} dead={l.get('dead_links')}"))
    except (ImportError, OSError, KeyError, TypeError, ValueError) as e:
        steps.append(_step("portal_no_dead_links_755", False, str(e)))

    # Known limitations sync (758)
    sync_ok, sync_detail = _known_limitations_sync()
    steps.append(_step("known_limitations_sync_758", sync_ok, sync_detail))

    # Build metadata (752)
    try:
        from tools.alpha_build_metadata_v1 import build_metadata
        m = build_metadata(report_path=workdir / "metadata.json")
        steps.append(_step("alpha_build_metadata_752", bool(m.get("ok")),
                           f"{m.get('version')} {m.get('test_count')} tests"))
    except (ImportError, OSError, KeyError, TypeError, ValueError) as e:
        steps.append(_step("alpha_build_metadata_752", False, str(e)))

    all_ok = all(s["ok"] for s in steps)
    failed = [s["name"] for s in steps if not s["ok"]]

    doc: dict[str, Any] = {
        "schema": "unified_product_alpha_gate_v1",
        "ok": all_ok,
        "verdict": "UNIFIED_PRODUCT_ALPHA_PASS" if all_ok else "UNIFIED_PRODUCT_ALPHA_FAIL",
        "passed": sum(1 for s in steps if s["ok"]),
        "total": len(steps),
        "failed_steps": failed,
        "steps": steps,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")

    print(f"\n{'='*52}", flush=True)
    print(f"  {doc['verdict']}  ({doc['passed']}/{doc['total']})", flush=True)
    if failed:
        print(f"  Failed: {failed}", flush=True)
    print(f"{'='*52}", flush=True)
    return doc


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--workdir", default=str(ROOT.parent / "_aurion_work_root" / "unified_product_760"))
    p.add_argument("--report", default=str(ROOT / "reports" / "unified_product_alpha_760.json"))
    a = p.parse_args()
    doc = run_gate(
        workdir=guard_repo_write(Path(a.workdir).resolve()),
        report_path=guard_repo_write(Path(a.report).resolve()),
    )
    sys.exit(0 if doc["ok"] else 1)
