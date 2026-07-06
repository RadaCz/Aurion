from __future__ import annotations

import json
from pathlib import Path

import pytest


def test_research_book_branching_is_mutually_exclusive(tmp_path: Path) -> None:
    from game.mvp.tick_runner import init_workdir
    from game.client_writer import write_command
    from game.mvp.tick_runner import run_tick
    from game.mvp.items import add_items

    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=100)
    (wd / "contract.json").write_text("{}", encoding="utf-8")

    # Register player
    write_command(str(wd), player_id="p1", command_type="REGISTER", payload={"nickname": "P1", "village_name": "V1", "x": 1, "y": 1}, client_request_id="reg")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    # Give both books.
    add_items(workdir=str(wd), player_id="p1", items={"book/soulbound_path_a": 1, "book/tradeable_path_b": 1})

    # Apply A
    write_command(str(wd), player_id="p1", command_type="RESEARCH_BOOK_APPLY", payload={"book_id": "book/soulbound_path_a"}, client_request_id="b1")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    # Applying B should be rejected (mutual exclusivity)
    write_command(str(wd), player_id="p1", command_type="RESEARCH_BOOK_APPLY", payload={"book_id": "book/tradeable_path_b"}, client_request_id="b2")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))
    # Verify COMMAND_REJECTED exists for the second apply attempt.
    evs = (wd / "events.jsonl").read_text(encoding="utf-8").splitlines()
    assert any(
        (json.loads(ln).get("type") == "COMMAND_REJECTED" and (json.loads(ln).get("payload") or {}).get("command_type") == "RESEARCH_BOOK_APPLY")
        for ln in evs
        if ln.strip()
    )
    # Verify research.json kept choice A.
    rdoc = json.loads((wd / "research.json").read_text(encoding="utf-8"))
    items = rdoc.get("items") if isinstance(rdoc, dict) else None
    assert isinstance(items, dict)
    st = items.get("p1")
    assert isinstance(st, dict)
    branches = st.get("branches")
    assert isinstance(branches, dict)
    assert branches.get("path") == "A"
