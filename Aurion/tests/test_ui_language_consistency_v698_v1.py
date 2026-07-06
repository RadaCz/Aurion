"""v699 — tutorial questline + UI language consistency."""

from __future__ import annotations

import json
from pathlib import Path

from clients.game_api.ui_labels import QUEST_TITLE_KEYS

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_tutorial_quest_ids_have_cs_i18n_keys():
    cs = _read("i18n/cs.js")
    qpath = ROOT / "game" / "content" / "quests" / "tutorial_questline_v2.json"
    doc = json.loads(qpath.read_text(encoding="utf-8"))
    quests = doc["questlines"]["tutorial_v2"]["quests"]
    for q in quests:
        qid = str(q.get("id") or "")
        key = QUEST_TITLE_KEYS.get(qid)
        assert key, f"missing QUEST_TITLE_KEYS for {qid}"
        assert f'"{key}"' in cs, f"missing cs.js key {key} for {qid}"


def test_build_queue_cs_labels():
    cs = _read("i18n/cs.js")
    for key in ("buildQueue.idle", "buildQueue.recommend", "buildQueue.building"):
        assert f'"{key}"' in cs
