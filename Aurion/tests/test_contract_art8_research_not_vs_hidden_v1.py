"""CONTRACT art. 8 — research must not be VS-hidden on the launcher world.

Contract sentence: "VÝZKUM: strom viditelný, Start research funguje…"
Criterion A: reachable by click from navigation.

Owner decision 2026-07-17: "research unhide ano, kontrakt čl. 8 platí."

Three audit iterations (2, 3, 4) reported research unreachable/unverifiable
on the launcher world because `enable_vs1` — which the launcher runs on
every world init — set `vertical_slice.ui_hide.research = True`. The nav
correctly respected the flag (that mechanism has its own guard,
test_nav_more_visibility_v1); the CONFIG was the violation.

This pins the launcher default: a world initialized via enable_vs1 leaves
research VISIBLE (act-based progression gating still applies), while the
out-of-canon surfaces (dao/wallet/shop/mafia) stay hidden.
"""

from __future__ import annotations

import json


def test_enable_vs1_leaves_research_visible_v1(tmp_path):
    from tools.enable_vertical_slice_v1 import enable_vs1

    wd = tmp_path / "w"
    wd.mkdir()
    cfg_path = enable_vs1(str(wd))
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    ui_hide = ((cfg.get("vertical_slice") or {}).get("ui_hide")) or {}

    assert ui_hide.get("research") is False, (
        "CONTRACT art.8 FAIL: the launcher world hides research "
        "(vertical_slice.ui_hide.research) — the backbone article is "
        "unreachable by click (owner decision 2026-07-17: unhide)."
    )
    for out_of_canon in ("dao", "wallet", "shop", "mafia"):
        assert ui_hide.get(out_of_canon) is True, (
            f"{out_of_canon} must stay VS-hidden (out of canon)"
        )
