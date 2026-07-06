"""Canonical play client bundle reader for static gate tools."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"

JS_ORDER = (
    "i18n/en.js",
    "i18n/cs.js",
    "js/i18n.js",
    "js/store.js",
    "js/assets.js",
    "js/api.js",
    "js/shell.js",
    "js/attention.js",
    "js/first_session.js",
    "js/coach.js",
    "js/village.js",
    "js/army.js",
    "js/travel.js",
    "js/world.js",
    "js/quests.js",
    "js/reports.js",
    "js/shell_rails.js",
    "js/app.js",
)


def read_canonical_play_client() -> str:
    """HTML shell plus linked JS modules — same surface as tests/play_client_src.play_client_js()."""
    parts = [(WEB / "play.html").read_text(encoding="utf-8")]
    for rel in JS_ORDER:
        parts.append((WEB / rel).read_text(encoding="utf-8"))
    return "\n".join(parts)


def claim_reward_in_bundle(bundle: str) -> bool:
    """Flow board may surface claim-reward in shell.js string templates."""
    return 'a.id==="claim_reward"' in bundle or 'id==="claim_reward"' in bundle
