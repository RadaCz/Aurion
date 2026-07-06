"""BLOK E gate: online smoke v2 builds correct single-domain public paths.

Pure unit test of the route map (no network). The /studio prefix must be added
for Studio surfaces; /api must be kept for Game.
"""

from __future__ import annotations

import pytest

pytestmark = [pytest.mark.gate, pytest.mark.contract]


def test_online_smoke_v2_path_map() -> None:
    from tools.aurion_online_smoke_v2 import game_path, studio_path

    # Game UI at /game/ (trailing slash so relative assets resolve); API keeps /api.
    assert game_path("/") == "/game/"
    assert game_path("/api/health") == "/api/health"

    # Studio surfaces get the /studio prefix (stripped by the proxy).
    assert studio_path("/") == "/studio/"
    assert studio_path("/health") == "/studio/health"
    assert studio_path("/catalog") == "/studio/catalog"
    # Studio's internal order route is /studio/order/create -> public double prefix.
    assert studio_path("/studio/order/create") == "/studio/studio/order/create"
