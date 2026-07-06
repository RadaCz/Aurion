from __future__ import annotations

from game.mvp.content_pack_v1 import list_npc_templates_v1


def test_content_pack_templates_unique_ids_v1() -> None:
    ts = list_npc_templates_v1()
    ids = [str(t.get("id") or "") for t in ts]
    assert ids, "content pack must have templates"
    assert all(i for i in ids), "template id must be non-empty"
    assert len(set(ids)) == len(ids), "template ids must be unique"
