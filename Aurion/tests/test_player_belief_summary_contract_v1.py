from __future__ import annotations

import json
import tempfile
from pathlib import Path

from aurion_core.canonical_json import canonical_dumps


def _has_empty_dict(obj) -> bool:
    if isinstance(obj, dict):
        if len(obj) == 0:
            return True
        for k in sorted(obj.keys(), key=lambda x: str(x)):
            if _has_empty_dict(obj.get(k)):
                return True
    if isinstance(obj, list):
        for it in obj:
            if _has_empty_dict(it):
                return True
    return False


def test_player_belief_summary_has_required_keys_and_is_human_parseable() -> None:
    from tools.player_belief_proof import generate_player_belief_summary

    with tempfile.TemporaryDirectory() as d:
        w = Path(d).resolve()
        (w / "reports").mkdir(parents=True, exist_ok=True)

        p = generate_player_belief_summary(repo_root=Path(".").resolve(), work_root=w, seed=7)
        obj = json.loads(p.read_text(encoding="utf-8"))

        assert isinstance(obj, dict)
        assert obj.get("schema") == "player_belief_summary_v1"

        required = [
            "ok",
            "seed",
            "last_tick",
            "built",
            "combat",
            "rewards",
            "next_objective",
            "threat_level",
            "raid_events_count",
            "player_rewards_total",
        ]
        for k in required:
            assert k in obj

        # Human-parseable constraints:
        # - combat must not be empty dict
        # - no empty objects anywhere
        assert isinstance(obj.get("combat"), dict) and len(obj.get("combat")) > 0
        assert _has_empty_dict(obj) is False

        # next_objective must be a non-empty string
        assert isinstance(obj.get("next_objective"), str) and obj.get("next_objective").strip() != ""
