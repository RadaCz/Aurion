from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sv = (ROOT / ".d122_full_service.py.bak").read_text(encoding="utf-8")
head = subprocess.check_output(
    ["git", "show", "HEAD:clients/game_api/service.py"],
    cwd=ROOT,
    encoding="utf-8",
    errors="replace",
)
pat = r'        if path == "/api/game/mafia":.*?        if path == "/api/game/squads":'
maf_head = re.search(pat, head, re.S).group(0)
sv = re.sub(pat, maf_head, sv, count=1, flags=re.S)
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
(ROOT / "clients/game_api/service.py").write_text(sv, encoding="utf-8", newline="\n")
print("ok")
