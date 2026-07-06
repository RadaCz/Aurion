from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def _load_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _pick_any_hero_template_id(*, repo_root: Path) -> str:
    gear_p = repo_root / "game" / "content" / "gear_v1.json"
    obj = _load_json(gear_p)
    temps = obj.get("gear_templates") if isinstance(obj, dict) else None
    assert isinstance(temps, list) and len(temps) > 0
    for it in temps:
        if isinstance(it, dict):
            tid = str(it.get("id") or "").strip()
            if tid:
                return tid
    raise AssertionError("NO_HERO_TEMPLATE_ID")


def test_salvage_hero_missing_rarity_is_rejected_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    (wd / "contract.json").write_text("{}", encoding="utf-8")

    write_command(str(wd), "p1", "FOUND_VILLAGE", {}, client_request_id="v")
    write_command(str(wd), "p1", "HERO_CREATE", {"class": "warrior"}, client_request_id="h")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    heroes = _load_json(wd / "heroes.json")
    hero = next(x for x in heroes.get("items") or [] if x.get("owner_id") == "p1")
    hero_id = str(hero.get("hero_id") or "")
    assert hero_id

    # Put a HERO template id into inventory.json, but omit explicit rarity.
    repo_root = Path(__file__).resolve().parents[1]
    template_id = _pick_any_hero_template_id(repo_root=repo_root)

    inv_p = wd / "inventory.json"
    if inv_p.exists():
        inv = _load_json(inv_p)
    else:
        inv = {"schema": "inventory_v1", "items": []}
    items = inv.get("items")
    assert isinstance(items, list)
    items.append(
        {
            "item_id": "it_missing_r",
            "type": "equipment",
            "key": template_id,
            "slot": "weapon",
            "qty": 1,
            "owner_id": "p1",
            "source": {"kind": "test"},
        }
    )
    inv_p.write_text(json.dumps(inv, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    write_command(
        str(wd),
        "p1",
        "SALVAGE_ITEM",
        {"hero_id": hero_id, "item_id": "it_missing_r"},
        client_request_id="tx_s",
    )
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    # Reject report must exist and contain the stable reason.
    rep_p = wd / "reports" / "gear_law_reject_it_missing_r.json"
    assert rep_p.exists()
    rep = _load_json(rep_p)
    assert rep.get("schema") == "gear_law_reject_v1"
    assert rep.get("ok") is False
    assert rep.get("reason") == "missing_rarity"
    cls = rep.get("classification")
    assert isinstance(cls, dict)
    assert cls.get("source_system") == "missing_rarity"