from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run


def _load_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def test_expedition_choice_can_mint_dungeon_key_t3_v1(tmp_path: Path) -> None:
    # This test targets the session-based expedition loop (EXPEDITION_START/CHOOSE)
    # and verifies that a content effect can mint a tier-3 dungeon key item.

    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")
    pid = "tg_1"

    # Deterministic candidates (no randomness). We pick the first tx that lands on the node
    # containing the MINT_ITEM effect.
    candidates = [
        "e_start_key_1",
        "e_start_key_2",
        "e_start_key_3",
        "e_start_key_4",
        "e_start_key_5",
        "e_start_key_6",
        "e_start_key_7",
        "e_start_key_8",
    ]

    found = False
    for start_tx in candidates:
        wd = tmp_path / start_tx
        wd.mkdir(parents=True, exist_ok=True)
        init_workdir(str(wd), seed=1, season_length_ticks=50)
        seed_demo(str(wd))

        players = _load_json(wd / "players.json")
        p = ((players.get("players") or {}).get(pid) or {})
        x = int(p.get("x") or 0)
        y = int(p.get("y") or 0)

        write_command(str(wd), pid, "EXPEDITION_START", {"x": x, "y": y}, client_request_id=start_tx)
        run(str(wd), contract_path=contract, ticks=1)

        players = _load_json(wd / "players.json")
        ex = (((players.get("players") or {}).get(pid) or {}).get("expedition") or {})
        sid = str(ex.get("session_id") or "")
        assert sid
        node_id = str(ex.get("node_id") or "")

        if node_id != "ruins_cache":
            continue

        # Choose A which contains the MINT_ITEM effect in content.
        write_command(str(wd), pid, "EXPEDITION_CHOOSE", {"session_id": sid, "choice": "A"}, client_request_id="e_choose_key")
        run(str(wd), contract_path=contract, ticks=12)

        rep_path = wd / "reports" / f"expedition_choice_{sid}_A.json"
        assert rep_path.exists()
        rep = _load_json(rep_path)

        minted = rep.get("minted")
        assert isinstance(minted, list)
        assert {"item_id": "key/dungeon_t3", "qty": 1} in minted

        items = _load_json(wd / "items.json")
        inv = ((items.get("players") or {}).get(pid) or {})
        got = ((inv.get("items") or {}).get("key/dungeon_t3") or {})
        assert int(got.get("qty") or 0) >= 1

        found = True
        break

    assert found, "failed to deterministically land on ruins_cache node within candidate tx ids"
