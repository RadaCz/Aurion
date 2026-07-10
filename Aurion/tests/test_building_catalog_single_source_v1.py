"""One building catalog = one truth (v711 Slice A).

Two catalogs existed: game/config/buildings_v1.json (10 buildings, no prereqs)
and game/content/villages/buildings_v1.json (16 buildings, prereqs). Verified
by grep: the ENGINE (tick_runner, game_api service, both catalog proof tools)
reads ONLY the content one; nothing anywhere read the config copy — it was a
diverging dead truth from the initial import. The config copy is deleted; this
guard keeps a second catalog from ever growing back.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

ROOT = Path(__file__).resolve().parents[1]


def test_config_copy_is_gone():
    assert not (ROOT / "game" / "config" / "buildings_v1.json").exists(), \
        "two building catalogs = two diverging truths; the content one is canonical"


def test_engine_reads_the_content_catalog():
    tick = (ROOT / "game" / "mvp" / "tick_runner.py").read_text(encoding="utf-8")
    svc = (ROOT / "clients" / "game_api" / "service.py").read_text(encoding="utf-8")
    for src in (tick, svc):
        assert 'content" / "villages" / "buildings_v1.json' in src.replace("'", '"'), \
            "engine must load game/content/villages/buildings_v1.json"


def test_content_catalog_is_wellformed():
    doc = json.loads((ROOT / "game" / "content" / "villages" / "buildings_v1.json")
                     .read_text(encoding="utf-8"))
    bs = doc.get("buildings") or doc
    assert isinstance(bs, dict) and "crop_field" in bs and "workshop" in bs
