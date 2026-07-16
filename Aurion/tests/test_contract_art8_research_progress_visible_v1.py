"""CONTRACT art. 8 — started research must be VISIBLE as in-progress.

Contract sentence: "VÝZKUM: strom viditelný, Start research funguje, efekt po
dokončení reálně platí a je vidět kde." Universal standard 4: "Nic nelže."

Playtester CONTRACT AUDIT 2026-07-16, finding (art. 8 B): "'Start research'
returns 200/queued but the tree shows 'Available / Start research' forever."

Root cause (write/read store mismatch — same class as the dungeon report
projection): the UI's doResearchStart sends payload {tech_id} WITHOUT
village_id, so tick_runner routes RESEARCH_START to the LEGACY player-scoped
store (game/alpha/research.py → research.json). read_status_summary's
research surface read ONLY the village-scoped research_state_v1 store, so
the active research never appeared. This test drives the ENGINE with the
EXACT UI payload shape and hard-asserts the surface shows the research as
active with the right key.
"""

from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def _first_tech_id() -> str:
    from game.alpha.research import load_tech
    repo_root = Path(__file__).resolve().parents[1]
    doc = load_tech(repo_root)
    tech = doc.get("tech") if isinstance(doc, dict) else {}
    # Prefer a tech with no prereqs so the start is accepted.
    for k in sorted(tech.keys()):
        t = tech.get(k) or {}
        if not (t.get("prereqs") or []):
            return str(k)
    return str(sorted(tech.keys())[0]) if tech else ""


def test_art8_started_research_projects_as_active_v1(tmp_path: Path) -> None:
    wd = tmp_path / "workdir"
    init_workdir(str(wd), seed=123, season_length_ticks=1000)
    (wd / "contract.json").write_text(
        json.dumps({"schema": "contract_v0", "world_seed": "123"}), encoding="utf-8")

    write_command(str(wd), player_id="player1", command_type="REGISTER",
                  payload={"nickname": "T", "village_name": "V", "x": 0, "y": 0},
                  client_request_id="reg")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    tech_id = _first_tech_id()
    assert tech_id, "art8 pre: tech catalog empty"

    # EXACT UI payload shape (research.js doResearchStart): {tech_id} only.
    write_command(str(wd), player_id="player1", command_type="RESEARCH_START",
                  payload={"tech_id": tech_id}, client_request_id="rs1")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    # Truth: the legacy store has the active record.
    from game.alpha.research import get_research_state
    st = get_research_state(str(wd), "player1")
    active = st.get("active") if isinstance(st, dict) else None
    assert isinstance(active, dict) and active.get("tech_id") == tech_id, (
        f"art8 pre: RESEARCH_START did not activate in the legacy store "
        f"(state={st!r}) — command rejected?"
    )

    # Projection: the status surface the UI renders MUST show it.
    from game.mvp.status_cli import read_status_summary
    status = read_status_summary(str(wd), "player1")
    rs = status.get("research_surface") or status.get("research") or {}
    if not rs:
        # surface may be nested under a different key; find it honestly
        for k, vv in status.items():
            if isinstance(vv, dict) and "research_active" in vv:
                rs = vv
                break
    assert rs, f"art8 FAIL: no research surface in status keys={list(status.keys())[:30]!r}"
    assert bool(rs.get("research_active")), (
        "CONTRACT art.8 FAIL: research is ACTIVE in the legacy store but the "
        "status research surface shows research_active=False — the tree lies "
        "('Available / Start research' forever, audit finding art.8 B)."
    )
    assert str(rs.get("active_key") or "") == tech_id, (
        f"art8 FAIL: surface active_key={rs.get('active_key')!r} != started {tech_id!r}"
    )
