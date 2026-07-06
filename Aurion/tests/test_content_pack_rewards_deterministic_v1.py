from __future__ import annotations

import json

from game.mvp.content_pack_v1 import get_template_by_id


def _canonical_json(obj: object) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n"


def test_content_pack_rewards_deterministic_v1() -> None:
    t1 = get_template_by_id("npc_camp_woodcutters")
    t2 = get_template_by_id("npc_camp_woodcutters")
    assert isinstance(t1, dict)
    assert isinstance(t2, dict)
    assert _canonical_json(t1.get("reward")) == _canonical_json(t2.get("reward"))
