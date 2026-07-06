"""One-shot: strip owner hunks, LF-normalize, stage D1.3.1 files."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

D131_FILES = [
    "game/mvp/ui_map_pois_v1.py",
    "game/persistence/__init__.py",
    "game/persistence/workdir_persistence_v1.py",
    "game/world/map_content_migration_v1.py",
    "game/world/map_generator.py",
    "game/world/map_poi_anchors_v1.py",
    "game/world/map_poi_occupancy_guard_v1.py",
    "game/world/map_poi_resolver_v1.py",
    "game/mvp/tick_runner.py",
    "game/mvp/status_cli.py",
    "game/mvp/dungeon_raid.py",
    "clients/game_api/service.py",
    "tests/test_dungeon_gear_drop_contract_v1.py",
    "tests/test_poi_occupancy_command_matrix_v1.py",
    "tests/test_poi_occupancy_guard_v1.py",
    "tests/test_poi_resolver_io_count_v1.py",
    "tests/test_poi_ssot_contract_v1.py",
    "tests/test_tier2_malformed_stamp_repair_v1.py",
    "tests/test_tier2_malformed_stamp_v1.py",
    "tests/test_tier2_migration_atomic_v2_v1.py",
    "tests/test_tier2_migration_lock_reentrancy_v1.py",
    "tests/test_world_layer_architecture_v1.py",
    "tests/test_workdir_persistence_parity_v1.py",
]


def head(path: str) -> str:
    return subprocess.check_output(
        ["git", "show", f"HEAD:{path}"],
        cwd=ROOT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def lf_write(path: Path, text: str) -> None:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    path.write_bytes(normalized.encode("utf-8"))


def strip_owner_hunks() -> None:
    commit_tr = ROOT / ".d131_commit_tick_runner.py.bak"
    if commit_tr.exists():
        lf_write(ROOT / "game/mvp/tick_runner.py", commit_tr.read_text(encoding="utf-8"))

    sc = (ROOT / "game/mvp/status_cli.py").read_text(encoding="utf-8")
    old_quest = (
        '    questline_id = "tutorial_v2"\n'
        "    quest_rail: dict = {}\n"
        "    try:\n"
        "        from game.mvp.quests_v1 import build_quest_rail, resolve_player_questline\n"
        "        _ql = resolve_player_questline(str(wd))\n"
        "        questline_id = _ql\n"
        "        quest_rail = build_quest_rail(str(wd), player_id=str(player_id), questline=_ql)\n"
        "        if isinstance(quest_rail, dict):\n"
        '            quest_rail["questline_id"] = _ql'
    )
    new_quest = (
        "    quest_rail: dict = {}\n"
        "    try:\n"
        "        from game.mvp.quests_v1 import build_quest_rail\n"
        '        quest_rail = build_quest_rail(str(wd), player_id=str(player_id), questline="tutorial_v2")'
    )
    sc = sc.replace(old_quest, new_quest)
    sc = sc.replace('        "questline_id": questline_id,\n        ', "")
    lf_write(ROOT / "game/mvp/status_cli.py", sc)

    sv = (ROOT / "clients/game_api/service.py").read_text(encoding="utf-8")
    head_sv = head("clients/game_api/service.py")
    mafia_head_m = re.search(
        r'        if path == "/api/game/mafia":.*?\n            return\n\n        if path == "/api/game/squads":',
        head_sv,
        re.S,
    )
    mafia_cur_m = re.search(
        r'        if path == "/api/game/mafia":.*?\n            return\n\n        if path == "/api/game/squads":',
        sv,
        re.S,
    )
    if mafia_head_m and mafia_cur_m:
        sv = sv.replace(mafia_cur_m.group(0), mafia_head_m.group(0))
    sv = sv.replace(
        "from game.mvp.quests_v1 import compute_player_quests, resolve_player_questline\n"
        '                questline = resolve_player_questline(self._get_workdir()) if quest_id.startswith("t2_") else None',
        "from game.mvp.quests_v1 import compute_player_quests\n"
        '                questline = "tutorial_v2" if quest_id.startswith("t2_") else None',
    )
    sv = sv.replace(
        '                print("[OPS_WARN] game_api service swallowed exception", str(e))\n'
        "            return\n\n"
        '        if path == "/api/game/dungeons/recent":',
        '                print("[OPS_WARN] game_api service swallowed exception", str(e))\n'
        "                return\n\n"
        '        if path == "/api/game/dungeons/recent":',
    )
    lf_write(ROOT / "clients/game_api/service.py", sv)


def normalize_all() -> None:
    for rel in D131_FILES:
        p = ROOT / rel
        if not p.exists():
            raise SystemExit(f"missing {rel}")
        lf_write(p, p.read_text(encoding="utf-8"))


def stage() -> None:
    subprocess.check_call(["git", "reset", "HEAD", "--"], cwd=ROOT)
    subprocess.check_call(
        ["git", "-c", "core.autocrlf=false", "add", "--"] + D131_FILES,
        cwd=ROOT,
    )


def restore_owner() -> None:
    owner_tr = ROOT / ".d131_owner_tick_runner.py.bak"
    if owner_tr.exists():
        (ROOT / "game/mvp/tick_runner.py").write_bytes(owner_tr.read_bytes())
    else:
        tr = (ROOT / "game/mvp/tick_runner.py").read_text(encoding="utf-8")
        if "fog_of_war_v1" not in tr:
            tr = tr.replace(
                'def _initial_seen_tiles(cx: int, cy: int, radius: int) -> List[str]:\n'
                '    """Deterministic initial fog-of-war reveal (Manhattan radius)."""\n'
                "    radius = max(0, int(radius))\n"
                "    out: List[str] = []\n"
                "    for dy in range(-radius, radius + 1):\n"
                "        for dx in range(-radius, radius + 1):\n"
                '            out.append(f"{cx + dx},{cy + dy}")\n'
                "    out.sort()\n"
                "    return out\n",
                'def _initial_seen_tiles(cx: int, cy: int, radius: int) -> List[str]:\n'
                "    from game.mvp.fog_of_war_v1 import initial_seen_tiles\n\n"
                "    return initial_seen_tiles(cx, cy, radius)\n",
            )
            lf_write(ROOT / "game/mvp/tick_runner.py", tr)
    for rel in ["game/mvp/status_cli.py", "clients/game_api/service.py"]:
        bak = ROOT / f".d131_full_{Path(rel).name}.bak"
        if bak.exists():
            (ROOT / rel).write_bytes(bak.read_bytes())


if __name__ == "__main__":
    import sys

    cmd = sys.argv[1] if len(sys.argv) > 1 else "stage"
    if cmd == "stage":
        strip_owner_hunks()
        normalize_all()
        stage()
    elif cmd == "restore":
        restore_owner()
    else:
        raise SystemExit(f"unknown: {cmd}")
