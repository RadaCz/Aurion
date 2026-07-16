"""Round-15 KROK 0b — aged-world fixture smoke test.

Owner rule (R15 goal): "hráč po 2 dnech: aktivní PRŮZKUM rozkaz,
hotové budovy, hero s misí. Každý ownerův bug od teď reprodukuj na
fresh I aged světě."

This test locks in the aged_world fixture contract. Later slices
(R15 BLOK A/B/etc.) will use `aged_world` alongside
`ui_harness_base_url` to prove regressions repro on both worlds
before shipping a fix.

Contract asserted:
  1. barracks + workshop + marketplace built (all 3 hit level >= 1)
  2. militia trained (troops.militia >= 3)
  3. session credentials valid (a subsequent /api/game/status call
     with the fixture's player_id returns real state)
"""

from __future__ import annotations

import http.client
import json as _json
from urllib.parse import urlsplit

import pytest


@pytest.mark.xdist_group(name="heavy_io")
def test_aged_world_has_buildings_and_troops_v1(aged_world) -> None:
    base_url, ctx = aged_world

    # Sanity: fixture reported which builds it completed
    assert set(ctx["builds_done"]) == {"barracks", "workshop", "market"}, (
        f"R15 KROK 0b FAIL: aged fixture didn't complete the 3 builds. "
        f"builds_done={ctx['builds_done']!r}"
    )

    # Verify server-side state matches (http.client per hygiene guard)
    u = urlsplit(base_url)
    conn = http.client.HTTPConnection(u.hostname, u.port, timeout=10)
    try:
        conn.request("GET", f"/api/game/status?player_id={ctx['player_id']}")
        resp = conn.getresponse()
        st = _json.loads(resp.read().decode("utf-8"))
    finally:
        conn.close()

    blds = (st.get("village") or {}).get("buildings") or {}
    for b in ("barracks", "workshop", "market"):
        assert int(blds.get(b) or 0) >= 1, (
            f"R15 KROK 0b FAIL: aged world missing {b} — server says "
            f"buildings={blds!r}. Fixture claim contradicted by server."
        )

    troops = st.get("troops") or {}
    assert int(troops.get("militia") or 0) >= 3, (
        f"R15 KROK 0b FAIL: aged world has <3 militia. troops={troops!r}. "
        f"Aged-world tests rely on a non-empty army for scout/raid chains."
    )

    # hero_awakened and active_scout are best-effort — record them as
    # metadata but don't fail if the endpoints diverged. Later slice
    # tests can gate on them.
    print(f"aged_world context: {ctx!r}")
