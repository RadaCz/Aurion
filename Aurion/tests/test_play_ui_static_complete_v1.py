"""Play client static completeness — no missing JS/CSS/asset files."""

from __future__ import annotations

import json
from pathlib import Path

from tests.play_client_src import JS_ORDER, WEB

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = WEB / "assets" / "assets.json"


def test_all_js_modules_on_disk():
    for rel in JS_ORDER:
        assert (WEB / rel).is_file(), rel


def test_play_html_links_all_js():
    html = (WEB / "play.html").read_text(encoding="utf-8")
    for rel in JS_ORDER:
        assert rel.replace("\\", "/") in html or rel.split("/")[-1] in html


def test_all_manifest_assets_on_disk():
    doc = json.loads(MANIFEST.read_text(encoding="utf-8"))
    for states in doc.get("buildings", {}).values():
        for rel in states.values():
            assert rel.startswith("assets/buildings/"), rel
            assert (ROOT / "aurion_web" / rel).is_file(), rel


def test_play_css_exists():
    assert (WEB / "play.css").is_file()
