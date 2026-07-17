"""HTTP smoke for canonical play.html and linked JS/CSS/assets."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_text
from tests.play_client_src import JS_ORDER, WEB

pytestmark = [pytest.mark.smoke, pytest.mark.t1, pytest.mark.ui]


def _play_static_paths() -> list[str]:
    paths = ["/play.html", "/play.css"]
    for rel in JS_ORDER:
        paths.append("/" + rel.replace("\\", "/"))
    manifest = json.loads((WEB / "assets" / "assets.json").read_text(encoding="utf-8"))
    for states in manifest.get("buildings", {}).values():
        for rel in states.values():
            paths.append("/" + rel)
            return paths
    return paths


def test_play_html_and_assets_served(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    repo_root = Path(__file__).resolve().parents[1]
    web_root = repo_root / "aurion_web"
    wd = tmp_path / "wd"
    wd.mkdir()

    with start_game_api_server(workdir=str(wd), web_root=str(web_root)) as (_httpd, port):
        host = "127.0.0.1"

        st, html, _hdrs = http_text(host, port, "GET", "/play.html")
        assert st == 200
        assert "<html" in html.lower()
        # play.css is linked with a cache-bust query (R15 KROK 0a, commit 469dfac:
        # the server rewrites ?v=<static> to a per-boot token), so match the href
        # prefix rather than the bare filename+quote.
        assert 'href="play.css' in html
        for rel in JS_ORDER:
            assert rel.split("/")[-1] in html

        for path in _play_static_paths():
            st_asset, body, _hdrs = http_text(host, port, "GET", path)
            assert st_asset == 200, path
            assert body.strip(), path
