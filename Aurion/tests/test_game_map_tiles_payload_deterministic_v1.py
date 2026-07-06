import json
from pathlib import Path

from tools.game_map_tiles_export import export_game_map_tiles


def test_game_map_tiles_payload_deterministic_v1(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[1]
    work_root = tmp_path / "work"

    export_game_map_tiles(repo_root=repo_root, work_root=work_root, seed=1)
    report_p = work_root / "reports" / "game_map_tiles.json"
    payload_p = work_root / "game" / "out" / "artifacts" / "map_tiles.json"
    b_report_1 = report_p.read_bytes()
    b_payload_1 = payload_p.read_bytes()

    export_game_map_tiles(repo_root=repo_root, work_root=work_root, seed=1)
    b_report_2 = report_p.read_bytes()
    b_payload_2 = payload_p.read_bytes()

    assert b_report_1 == b_report_2
    assert b_payload_1 == b_payload_2

    payload_obj = json.loads(b_payload_1.decode("utf-8"))
    tiles = payload_obj.get("tiles")
    assert isinstance(tiles, list)
    # Deterministic ordering: lexicographic by (y, x, kind).
    coords = []
    for t in tiles:
        assert isinstance(t, dict)
        assert set(t.keys()) >= {"x", "y", "kind"}
        coords.append((int(t["y"]), int(t["x"]), str(t["kind"])))
    assert coords == sorted(coords)
