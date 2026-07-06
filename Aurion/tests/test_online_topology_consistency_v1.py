"""Online topology consistency (Online Operating Baseline, BLOK B).

One canonical production truth for ports. The canonical public path is Caddy +
systemd:

    Game service   127.0.0.1:18098
    Studio service 127.0.0.1:18080

These three files must agree:
    deploy/linux/Caddyfile                       (reverse proxy upstreams)
    deploy/linux/systemd/aurion-game.service     (--port)
    deploy/linux/systemd/aurion-studio.service   (--port)
    deploy/.env.production                        (AURION_PORT / STUDIO_PORT)

The nginx + docker-compose pair is a self-consistent ALTERNATIVE (containers
publish Game 8098 / Studio 8099) and is intentionally exempt here, but it must
stay clearly marked as an alternative so it is not mistaken for canonical truth.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.gate, pytest.mark.contract]

REPO = Path(__file__).resolve().parents[1]

GAME_PORT = 18098
STUDIO_PORT = 18080


def _read(rel: str) -> str:
    return (REPO / rel).read_text(encoding="utf-8")


def test_canonical_systemd_units_use_production_ports() -> None:
    game = _read("deploy/linux/systemd/aurion-game.service")
    studio = _read("deploy/linux/systemd/aurion-studio.service")
    assert f"--port {GAME_PORT}" in game, "game systemd unit must use canonical port 18098"
    assert f"--port {STUDIO_PORT}" in studio, "studio systemd unit must use canonical port 18080"


def test_env_production_uses_production_ports() -> None:
    env = _read("deploy/.env.production")
    assert f"AURION_PORT={GAME_PORT}" in env, "env.production AURION_PORT must be 18098"
    assert f"STUDIO_PORT={STUDIO_PORT}" in env, "env.production STUDIO_PORT must be 18080"


def test_canonical_caddyfile_targets_production_ports() -> None:
    caddy = _read("deploy/linux/Caddyfile")
    assert f"127.0.0.1:{GAME_PORT}" in caddy, "canonical Caddyfile must proxy to Game 18098"
    assert f"127.0.0.1:{STUDIO_PORT}" in caddy, "canonical Caddyfile must proxy to Studio 18080"
    # No drift: local-dev ports and the docker studio port must not appear as
    # upstreams in the canonical production proxy.
    assert "127.0.0.1:8098" not in caddy, "canonical Caddyfile must not target dev port 8098"
    assert "127.0.0.1:8080" not in caddy, "canonical Caddyfile must not target dev port 8080"
    assert "127.0.0.1:8099" not in caddy, "canonical Caddyfile must not target docker port 8099"


def test_alternative_paths_are_clearly_marked() -> None:
    # nginx + docker-compose are the alternative path; they must say so, so the
    # 8098/8099 ports there are not mistaken for the canonical truth.
    nginx = _read("deploy/nginx.conf")
    assert "ALTERNATIVE" in nginx, "nginx.conf must be marked as the ALTERNATIVE deploy path"
