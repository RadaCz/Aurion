"""Guardian layer: Keys invariant guard.

Kontrola: keys_minted_by_tier – keys_spent_by_tier >= 0
Alert, ne runtime block - ekonomická kontrola, ne hard limit.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from aurion_core.canonical_json import canonical_dumps


def check_keys_invariant(workdir: str) -> Dict[str, Any]:
    """Guard: keys_minted_by_tier >= keys_spent_by_tier (per tier).
    
    Returns:
        {
            "ok": bool,
            "violations": [{"tier": str, "minted": int, "spent": int, "diff": int}],
            "warnings": [str],
            "stats": {...}
        }
    """
    wpath = Path(workdir) / "world.json"
    if not wpath.exists():
        return {"ok": True, "violations": [], "warnings": ["world.json missing"], "stats": {}}
    
    try:
        wdoc = json.loads(wpath.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
        return {"ok": False, "violations": [], "warnings": ["world.json read failed"], "stats": {}}
    
    stats = wdoc.get("stats") if isinstance(wdoc.get("stats"), dict) else {}
    if not isinstance(stats, dict):
        return {"ok": True, "violations": [], "warnings": ["stats missing"], "stats": {}}
    
    minted_by_tier = stats.get("keys_minted_by_tier") if isinstance(stats.get("keys_minted_by_tier"), dict) else {}
    spent_by_tier = stats.get("keys_spent_by_tier") if isinstance(stats.get("keys_spent_by_tier"), dict) else {}
    
    violations: List[Dict[str, Any]] = []
    all_tiers = set()
    if isinstance(minted_by_tier, dict):
        all_tiers.update(minted_by_tier.keys())
    if isinstance(spent_by_tier, dict):
        all_tiers.update(spent_by_tier.keys())
    
    for tier in sorted(all_tiers):
        minted = int(minted_by_tier.get(tier, 0) or 0)
        spent = int(spent_by_tier.get(tier, 0) or 0)
        diff = minted - spent
        
        if diff < 0:
            violations.append({
                "tier": str(tier),
                "minted": int(minted),
                "spent": int(spent),
                "diff": int(diff),
                "severity": "WARN",  # Alert, ne runtime block
            })
    
    ok = len(violations) == 0
    warnings: List[str] = []
    if not ok:
        warnings.append(f"Keys invariant violation: {len(violations)} tier(s) with negative net supply")
    
    # Write alert to ops/ (non-blocking)
    if violations:
        _write_keys_guard_alert(workdir, violations=violations, stats=stats)
    
    return {
        "ok": ok,
        "violations": violations,
        "warnings": warnings,
        "stats": {
            "keys_minted_by_tier": dict(minted_by_tier) if isinstance(minted_by_tier, dict) else {},
            "keys_spent_by_tier": dict(spent_by_tier) if isinstance(spent_by_tier, dict) else {},
            "keys_minted_total": int(stats.get("keys_minted_total", 0) or 0),
            "keys_spent_total": int(stats.get("keys_spent_total", 0) or 0),
        },
    }


def _write_keys_guard_alert(workdir: str, *, violations: List[Dict[str, Any]], stats: Dict[str, Any]) -> None:
    """Zapsat alert do ops/keys_guard_alerts.jsonl (bounded)."""
    ops = Path(workdir) / "ops"
    ops.mkdir(parents=True, exist_ok=True)
    p = ops / "keys_guard_alerts.jsonl"
    
    wpath = Path(workdir) / "world.json"
    tick = 0
    try:
        if wpath.exists():
            wdoc = json.loads(wpath.read_text(encoding="utf-8"))
            if isinstance(wdoc, dict):
                tick = int(wdoc.get("tick", 0) or 0)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
        raise AssertionError("GUARDIAN_KEYS_TICK_LOAD_FAILED") from e
    
    alert = {
        "schema": "keys_guard_alert_v1",
        "tick": int(tick),
        "violations": violations,
        "stats_snapshot": dict(stats),
    }
    
    with p.open("a", encoding="utf-8") as f:
        f.write(canonical_dumps(alert) + "\n")
    
    # Bounded tail: keep last 1000 alerts
    try:
        lines = p.read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError, TypeError, UnicodeDecodeError):
        return
    if len(lines) > 1000:
        tail = "\n".join(lines[-1000:]) + "\n"
        p.write_text(tail, encoding="utf-8")
