from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
t = (ROOT / "game/mvp/tick_runner.py").read_text(encoding="utf-8")
old = (
    'def _initial_seen_tiles(cx: int, cy: int, radius: int) -> List[str]:\n'
    '    """Deterministic initial fog-of-war reveal (Manhattan radius)."""\n'
    "    radius = max(0, int(radius))\n"
    "    out: List[str] = []\n"
    "    for dy in range(-radius, radius + 1):\n"
    "        for dx in range(-radius, radius + 1):\n"
    '            out.append(f"{cx + dx},{cy + dy}")\n'
    "    out.sort()\n"
    "    return out\n"
)
new = (
    'def _initial_seen_tiles(cx: int, cy: int, radius: int) -> List[str]:\n'
    "    from game.mvp.fog_of_war_v1 import initial_seen_tiles\n\n"
    "    return initial_seen_tiles(cx, cy, radius)\n"
)
if old in t:
    t = t.replace(old, new)
(ROOT / ".d131_owner_tick_runner.py.bak").write_bytes(t.encode("utf-8").replace(b"\r\n", b"\n").replace(b"\r", b"\n"))
print("ok", "fog_of_war" in t)
