"""Aggregate canonical play client sources (shell + modules) for contract tests."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"

JS_ORDER = (
    "i18n/en.js",
    "js/i18n.js",
    "js/onboard_banner.js",
    "js/dom.js",
    "js/store.js",
    "js/assets.js",
    "js/session_guest_stub.js",
    "js/api.js",
    "js/shell.js",
    "js/attention.js",
    "js/first_session.js",
    "js/coach.js",
    "js/village.js",
    "js/research.js",
    "js/army.js",
    "js/travel.js",
    "js/world.js",
    "js/combat.js",
    "js/expedition.js",
    "js/quests.js",
    "js/reports.js",
    "js/shell_rails.js",
    "js/first_day_checklist.js",
    "js/villagers.js",
    "js/notifications.js",
    "js/market.js",
    "js/juice.js",
    "js/play_chrome.js",
    "js/game_modal.js",
    "js/map_interact.js",
    "js/spawn_register.js",
    "js/village_juice.js",
    "js/rally_hub.js",
    "js/alliance_hub.js",
    "js/season_hub.js",
    "js/dungeon_hub.js",
    "js/expedition_arc.js",
    "js/kingdom_hub.js",
    "js/taskmaster_dock.js",
    "js/build_queue_dock.js",
    "js/defense_decision.js",
    "js/next_action_chip.js",
    "js/onboard_play.js",
    "js/onboard_funnel.js",
    "js/app.js",
)


def play_html() -> str:
    return (WEB / "play.html").read_text(encoding="utf-8")


def current_version() -> str:
    return (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip()


def play_client_js() -> str:
    parts = [play_html()]
    for rel in JS_ORDER:
        parts.append((WEB / rel).read_text(encoding="utf-8"))
    return "\n".join(parts)


def play_client_bundle() -> str:
    """HTML + linked CSS + JS — full static client surface."""
    css_parts = [
        (WEB / "play.css").read_text(encoding="utf-8"),
        (WEB / "play-scene.css").read_text(encoding="utf-8"),
        (WEB / "play-uix.css").read_text(encoding="utf-8"),
        (WEB / "play-travian-ui.css").read_text(encoding="utf-8"),
    ]
    return play_client_js() + "\n" + "\n".join(css_parts)
