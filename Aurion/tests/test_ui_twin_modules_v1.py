"""UI twin guard: web_ui vs telegram_mini_app shared modules."""

from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "clients" / "game_api" / "web_ui" / "ui"
TG = ROOT / "clients" / "telegram_mini_app" / "static" / "ui"

# Files allowed to differ (platform-specific or actively diverging — edit both when changing).
_ALLOWED_DRIFT: frozenset[str] = frozenset({
    "ui_core_impl.js",
    "ui_tabs_impl.js",
    "modules/ui_map.js",
    "modules/ui_layout.js",
    "modules/ui_boot.js",
    "modules/ui_errors.js",
    "modules/ui_expedition.js",
    "modules/ui_quests.js",
    "modules/ui_reports.js",
})


def _sha(rel: str, base: Path) -> str:
    p = base / rel
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_shared_ui_modules_in_sync_or_allowlisted() -> None:
    """Primary player UI is aurion_web/play.html; legacy twins must not drift silently."""
    assert WEB.is_dir() and TG.is_dir()
    web_files = {str(p.relative_to(WEB)).replace("\\", "/") for p in WEB.rglob("*.js")}
    tg_files = {str(p.relative_to(TG)).replace("\\", "/") for p in TG.rglob("*.js")}
    shared = sorted(web_files & tg_files)
    drift = []
    for rel in shared:
        if rel in _ALLOWED_DRIFT:
            continue
        if _sha(rel, WEB) != _sha(rel, TG):
            drift.append(rel)
    assert not drift, (
        "UI split-brain: these shared modules differ between web_ui and telegram (sync or allowlist):\n"
        + "\n".join(f"  {d}" for d in drift)
    )
