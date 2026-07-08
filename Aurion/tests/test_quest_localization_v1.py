"""Track B slice 3 — tutorial quest copy localization.

Tutorial quest items must carry i18n keys (title_key/desc_key + CTA label_key)
so CS players read the questline in Czech. Localized in the enrich layer
(clients.game_api.ui_labels), NOT the shared quest JSON (collision risk) and NOT
the service monolith. English title/description/label kept as fallback.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from clients.game_api.ui_labels import enrich_quest_item, TUTORIAL_QUEST_COPY_IDS

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def _tutorial_steps():
    d = json.loads((ROOT / "game/content/quests/tutorial_questline_vs1.json").read_text(encoding="utf-8"))
    out = []
    for ql in d["questlines"].values():
        out.extend(ql["quests"])
    return out


def test_enrich_adds_desc_and_cta_keys():
    item = {"id": "t2_build_barracks", "title": "Build Barracks Level 1",
            "description": "Train troops...", "cta": {"label": "Build Barracks", "action": "x"}}
    out = enrich_quest_item(item)
    assert out["title_key"] == "quest.t2_build_barracks"
    assert out["desc_key"] == "quest.t2_build_barracks.desc"
    assert out["cta"]["label_key"] == "quest.t2_build_barracks.cta"
    # English fallbacks preserved
    assert out["description"] and out["cta"]["label"]


def test_enrich_is_deterministic_and_idempotent():
    base = {"id": "t2_train_militia", "cta": {"label": "Train Militia"}}
    a = enrich_quest_item(dict(base, cta=dict(base["cta"])))
    b = enrich_quest_item(dict(base, cta=dict(base["cta"])))
    assert a["desc_key"] == b["desc_key"] == "quest.t2_train_militia.desc"
    assert a["cta"]["label_key"] == b["cta"]["label_key"]


def test_every_tutorial_step_is_covered():
    ids = {s["id"] for s in _tutorial_steps()}
    assert ids == set(TUTORIAL_QUEST_COPY_IDS), "copy id set must match the questline exactly"


def test_desc_and_cta_i18n_parity_and_match_source():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for s in _tutorial_steps():
        qid = s["id"]
        for suffix, source in (("desc", s.get("description")), ("cta", (s.get("cta") or {}).get("label"))):
            key = f"quest.{qid}.{suffix}"
            assert f'"{key}"' in en, f"en.js missing {key}"
            assert f'"{key}"' in cs, f"cs.js missing {key}"
            # EN is the SSOT: the moved English must equal the source copy
            m = re.search(r'"%s"\s*:\s*"((?:[^"\\]|\\.)*)"' % re.escape(key), en)
            assert m, f"could not read en value for {key}"
            # en.js stores literal UTF-8; only JS string escapes for quote/backslash need undoing
            en_val = m.group(1).replace('\\"', '"').replace("\\\\", "\\")
            assert en_val == source, f"{key}: en text drifted from questline source"


def test_frontend_renders_quest_keys():
    q = _read("js/quests.js")
    assert "desc_key" in q and "label_key" in q, "quests.js must render desc_key + cta label_key"
