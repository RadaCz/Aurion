"""A4 (solo-core brief) — expedition template integrity + the narrative-batch contract.

Every indexed expedition template must be a WALKABLE event: each step's next_step_id
resolves, every path reaches an is_end step, DCs stay within the live d6+stat band, and
rewards carry both success and fail branches (the walker in game/alpha/expeditions.py
rolls d6 + hero stat vs dc per choice; the final step's roll picks the reward branch).

Also locks the A4 batch itself: the four narrative templates (crossroads_01, caves_01,
hunt_01, shrine_01) are indexed, key-free (own loot identity — expeditions must be worth
it by themselves, not as key vendors), and the offer catalog summarizes their weighted
loot (the summary used to show nothing for weighted-list loot).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

ROOT = Path(__file__).resolve().parents[1]
EXP = ROOT / "game" / "content" / "expeditions"

A4_KEYS = ("crossroads_01", "caves_01", "hunt_01", "shrine_01")


def _index_keys() -> list[str]:
    idx = json.loads((EXP / "index.json").read_text(encoding="utf-8"))
    return [str(i["key"]) for i in idx.get("items", []) if isinstance(i, dict) and i.get("key")]


def test_every_indexed_template_is_walkable_v1() -> None:
    for key in _index_keys():
        p = EXP / f"{key}.json"
        assert p.is_file(), f"{key}: indexed but template file missing"
        tpl = json.loads(p.read_text(encoding="utf-8"))
        steps = tpl.get("steps") or []
        assert steps, f"{key}: no steps"
        by_id = {str(s.get("id")): s for s in steps if isinstance(s, dict)}
        ends = {sid for sid, s in by_id.items() if s.get("is_end")}
        assert ends, f"{key}: no is_end step"
        for sid, s in by_id.items():
            for ch in s.get("choices") or []:
                nxt = str(ch.get("next_step_id") or "").strip()
                if nxt:
                    assert nxt in by_id, f"{key}: step {sid} choice {ch.get('id')} -> missing step {nxt!r}"
                dc = int(ch.get("dc") or 0)
                assert 1 <= dc <= 8, f"{key}: step {sid} choice {ch.get('id')} dc={dc} outside the d6+stat band"
                assert str(ch.get("stat") or "") in ("str", "dex", "int"), f"{key}: step {sid} bad stat"
        # every non-end step must lead somewhere (explicitly or by template order fallback)
        ids = [str(s.get("id")) for s in steps]
        for sid, s in by_id.items():
            if s.get("is_end"):
                continue
            has_exit = any(str(c.get("next_step_id") or "").strip() for c in s.get("choices") or [])
            if not has_exit:
                # walker falls back to the NEXT step in template order — it must exist
                assert ids.index(sid) + 1 < len(ids), f"{key}: step {sid} dead-ends (no next, last in order)"
        rewards = tpl.get("rewards") or {}
        assert isinstance(rewards.get("success"), dict), f"{key}: rewards.success missing"
        assert isinstance(rewards.get("fail"), dict), f"{key}: rewards.fail missing"


def test_a4_narrative_batch_indexed_and_key_free_v1() -> None:
    keys = _index_keys()
    for k in A4_KEYS:
        assert k in keys, f"A4 template {k} not indexed"
        tpl = json.loads((EXP / f"{k}.json").read_text(encoding="utf-8"))
        success = (tpl.get("rewards") or {}).get("success") or {}
        assert not success.get("key_drop_table"), f"{k}: A4 templates carry their OWN loot, not keys"
        for d in success.get("drops") or []:
            items = d.get("items") if isinstance(d, dict) else {}
            assert not any(str(i).startswith("key/") for i in (items or {})), f"{k}: key drop found"


def test_crossroads_full_drive_resolves_and_rewards_v1(tmp_path: Path) -> None:
    """End-to-end via REAL commands (probe-verified, seed 123): send → travel →
    start → choose parley/story/shake → RESOLVED with xp + an expedition-source
    item mint (the voucher faucet extension this batch made)."""
    from game.client_writer import write_command
    from game.mvp.tick_runner import init_workdir, run_tick

    wd = tmp_path / "w"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=123, season_length_ticks=300)
    (wd / "contract.json").write_text(
        json.dumps({"schema": "contract_v0", "world_seed": "123"}) + "\n", encoding="utf-8"
    )

    def tick(n: int = 1) -> None:
        for _ in range(n):
            run_tick(str(wd), contract_path=str(wd / "contract.json"))

    write_command(str(wd), player_id="p1", command_type="REGISTER",
                  payload={"nickname": "T", "village_name": "V", "x": 5, "y": 5},
                  client_request_id="reg")
    tick()
    doc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    vid = next(k for k, v in doc["villages"].items() if v.get("owner_id") == "p1")
    write_command(str(wd), player_id="p1", command_type="HERO_CREATE", payload={}, client_request_id="hero")
    tick()
    heroes = json.loads((wd / "heroes.json").read_text(encoding="utf-8"))
    hero = next(h for h in heroes["items"] if h.get("owner_id") == "p1")
    xp0 = int(hero.get("xp") or 0)

    write_command(str(wd), player_id="p1", command_type="EXPEDITION_SEND",
                  payload={"hero_id": hero["hero_id"], "expedition_key": "crossroads_01",
                           "from_village_id": vid},
                  client_request_id="send")
    tick(4)
    exps = json.loads((wd / "expeditions.json").read_text(encoding="utf-8"))
    it = [x for x in exps["items"] if x.get("owner_id") == "p1"][-1]
    assert it.get("status") == "ARRIVED", f"expected ARRIVED after travel, got {it.get('status')}"
    eid = it["expedition_id"]
    write_command(str(wd), player_id="p1", command_type="EXPEDITION_START",
                  payload={"expedition_id": eid}, client_request_id="start")
    tick()
    for i, ch in enumerate(("parley", "story", "shake")):
        write_command(str(wd), player_id="p1", command_type="EXPEDITION_CHOOSE",
                      payload={"expedition_id": eid, "choice_id": ch},
                      client_request_id=f"ch{i}")
        tick()
    exps = json.loads((wd / "expeditions.json").read_text(encoding="utf-8"))
    it = next(x for x in exps["items"] if x.get("expedition_id") == eid)
    assert it.get("status") == "RESOLVED", f"expedition did not resolve: {it.get('status')}"

    heroes = json.loads((wd / "heroes.json").read_text(encoding="utf-8"))
    hero2 = next(h for h in heroes["items"] if h.get("owner_id") == "p1")
    assert int(hero2.get("xp") or 0) > xp0, "expedition resolution must grant hero xp"
    items_doc = json.loads((wd / "items.json").read_text(encoding="utf-8"))
    fung = ((items_doc.get("players") or {}).get("p1") or {}).get("fungible") or {}
    assert fung.get("voucher/craft_boost_t1", 0) == 1, (
        f"deterministic drop (seed 123, this walk) must mint the voucher exactly once; items={fung}"
    )
    assert (wd / "replays").exists() and any((wd / "replays").glob("*.json")), "expedition replay missing"


def test_catalog_summarizes_weighted_loot_v1() -> None:
    from clients.game_api.expedition_catalog import build_expedition_catalog

    cat = build_expedition_catalog(repo_root=ROOT)
    by_key = {i["key"]: i for i in cat["items"]}
    for k in A4_KEYS:
        assert k in by_key, f"{k} missing from the offer catalog"
        reward = by_key[k].get("reward") or {}
        assert reward.get("loot"), f"{k}: offer card shows no loot despite weighted loot variants"
        assert reward.get("key") is False
    # The pre-existing weighted-loot template benefits too.
    if "ruins_07" in by_key:
        assert (by_key["ruins_07"].get("reward") or {}).get("loot"), "ruins_07 weighted loot not summarized"
