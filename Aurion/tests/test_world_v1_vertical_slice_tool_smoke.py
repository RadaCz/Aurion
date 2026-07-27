from __future__ import annotations
import pytest

pytestmark = [pytest.mark.t0, pytest.mark.smoke]

import json
from pathlib import Path

def test_world_v1_vertical_slice_tool_smoke(tmp_path: Path) -> None:
    """WORLD v1 must prove: fog scan -> PvP -> PvE expedition -> item market -> resource market -> alliance -> season."""
    from tools.world_v1_run import run_world_v1

    wd = tmp_path / "world_v1"
    res = run_world_v1(workdir=wd, seed=1)
    assert res.ok is True
    rp = Path(res.report_path)
    assert rp.exists()
    payload = json.loads(rp.read_text(encoding="utf-8"))
    assert payload.get("ok") is True

    assert payload.get("ruleset_id") == "world_v1"

    villages = payload.get("villages") or {}
    assert villages.get("alice")
    assert villages.get("bob")

    assert isinstance(payload.get("alliance_tag"), str) and payload.get("alliance_tag")

    # PvP must emit at least one COMMAND_REJECTED (cooldown or protection)
    pvp = payload.get("pvp")
    assert isinstance(pvp, dict)
    assert int(pvp.get("rejects_count") or 0) >= 1
    rr = pvp.get("reject_reasons")
    assert isinstance(rr, list)
    assert any(isinstance(x, str) and x for x in rr)
    # WORLD v1 must demonstrate BOTH: newbie shield + cooldown
    assert "target_newbie_protected" in rr
    assert "attack_cooldown" in rr

    # Market proof
    market = payload.get("market")
    assert isinstance(market, dict)
    assert isinstance(market.get("offer_id"), str) and market.get("offer_id")

    # PvE expedition proof: Alice must have obtained a key; Bob at least one book.
    pve = payload.get("pve")
    assert isinstance(pve, dict)
    exps = (pve.get("expeditions") or {})
    assert isinstance(exps, dict)
    alice_exp = exps.get("alice")
    bob_exp = exps.get("bob")
    assert isinstance(alice_exp, dict) and alice_exp.get("ok") is True
    assert isinstance(bob_exp, dict) and bob_exp.get("ok") is True
    alice_f = alice_exp.get("fungible") or {}
    bob_f = bob_exp.get("fungible") or {}
    # PR #24 (e47d51d) lowered the tutorial expedition's guaranteed key to key/dungeon_t1 (enters the
    # first dungeon; a clear then drops the next tier). Accept any dungeon key tier.
    assert (
        int(alice_f.get("key/dungeon_t1") or 0) >= 1
        or int(alice_f.get("key/dungeon_t2") or 0) >= 1
        or int(alice_f.get("key/dungeon_t3") or 0) >= 1
    )
    assert int(bob_f.get("book/basic") or 0) >= 1

    # Item market proof
    im = payload.get("item_market")
    assert isinstance(im, dict)
    assert isinstance(im.get("offer_id"), str) and im.get("offer_id")

    # Season export + rewards proof
    season = payload.get("season")
    assert isinstance(season, dict)
    export = season.get("export")
    assert isinstance(export, dict) and export.get("ok") is True
    rewards = season.get("rewards")
    assert isinstance(rewards, dict) and rewards.get("ok") is True

    # Region control report exists
    rc = wd / "reports" / "region_control_v1.json"
    assert rc.exists()
