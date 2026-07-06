from __future__ import annotations

import json
from pathlib import Path

from game.alpha.expeditions import apply_expedition_send, apply_expedition_start, apply_expedition_choose
from game.alpha.heroes import apply_hero_create


def _read_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _run_ruins_01(workdir: str, repo_root: Path, first_choice: str, mid_choice: str, end_choice: str) -> dict:
    world = {"tick": 0, "seed": 1, "world_seed": "1"}
    apply_hero_create(world, {"player_id": "tg_1", "payload": {"class": "warrior"}}, workdir)

    r_send = apply_expedition_send(
        world,
        {"id": "c1", "player_id": "tg_1", "payload": {"hero_id": "hero_tg_1", "expedition_key": "ruins_01"}, "client_request_id": "x"},
        workdir,
        repo_root,
    )
    world["tick"] = int(r_send["arrive_tick"])
    apply_expedition_start(world, {"id": "c2", "player_id": "tg_1", "payload": {"expedition_id": r_send["expedition_id"]}}, workdir, repo_root)

    # step s0 -> s1/s2
    r = apply_expedition_choose(world, {"id": "c3", "player_id": "tg_1", "payload": {"expedition_id": r_send["expedition_id"], "choice_id": first_choice}}, workdir, repo_root)
    assert r["ok"] is True
    assert r.get("resolved") is False

    # mid step -> s3_end
    r = apply_expedition_choose(world, {"id": "c4", "player_id": "tg_1", "payload": {"expedition_id": r_send["expedition_id"], "choice_id": mid_choice}}, workdir, repo_root)
    assert r["ok"] is True
    assert r.get("resolved") is False

    # end step resolve
    r = apply_expedition_choose(world, {"id": "c5", "player_id": "tg_1", "payload": {"expedition_id": r_send["expedition_id"], "choice_id": end_choice}}, workdir, repo_root)
    assert r["ok"] is True
    assert r.get("resolved") is True
    return r


def test_expedition_v1_resolve_deterministic(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[1]

    # same inputs twice -> same replay content
    w1 = tmp_path / "w1"
    w1.mkdir()
    r1 = _run_ruins_01(str(w1), repo_root, first_choice="force", mid_choice="push", end_choice="open")
    replay_a = _read_json(w1 / r1["replay_ref"]["path"])
    assert "steps" in replay_a and len(replay_a["steps"]) >= 3

    w2 = tmp_path / "w2"
    w2.mkdir()
    r2 = _run_ruins_01(str(w2), repo_root, first_choice="force", mid_choice="push", end_choice="open")
    replay_b = _read_json(w2 / r2["replay_ref"]["path"])

    assert replay_a == replay_b

    # different first branch -> different replay seed
    w3 = tmp_path / "w3"
    w3.mkdir()
    r3 = _run_ruins_01(str(w3), repo_root, first_choice="sneak", mid_choice="dash", end_choice="open")
    replay_c = _read_json(w3 / r3["replay_ref"]["path"])

    assert replay_a["seed"] != replay_c["seed"]
