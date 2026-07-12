"""Alliance Hub's own-alliance member roster never rendered.

js/alliance_hub.js's openAllianceHubModal() sourced `mine` from
`S.status.alliance` — a thin summary built by status_cli.py
(tag/name/role/members_count only, see game/mvp/status_cli.py:942-964). It
never carries a `members` array. The actual full roster (members +
members_map) only exists on GET /api/game/alliances's `alliance` (singular)
field (clients/game_api/service.py:5036-5074) — which the JS fetched via
fetchAlliancesList() but then discarded (it read `d.alliances`/`d.items`,
keys the endpoint never sets) instead of using `d.alliance` for `mine`.

Even with the source fixed, allianceHubBodyHtml()'s per-member render
assumed each entry in `mine.members` was an object with `.player_id`/
`.role` fields. The real backend shape is a flat list of player-id
STRINGS (`a["members"] = sorted([str(x) for x in mem ...])`,
service.py:5071), with roles held separately in `a["members_map"]` (pid ->
{role, joined_tick}, service.py:5055-5070). `m.player_id` on a bare string
is always undefined, so every member row rendered as a bare "?" even once
the source was corrected.

Found live: booting the real preview stack and reading the actual backend
contract, via the same "render function wired into real UI, zero test
coverage" method that caught the villagers.js rally-strip crash earlier
this session. 100% reproducible for every player, every session — the
roster section either never renders or renders every member as "?".
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def _fn_body(src: str, header: str) -> str:
    i = src.index(header)
    start = src.index("{", i)
    depth = 0
    for j in range(start, len(src)):
        if src[j] == "{":
            depth += 1
        elif src[j] == "}":
            depth -= 1
            if depth == 0:
                return src[start : j + 1]
    raise AssertionError(f"unbalanced braces after {header!r}")


def test_open_alliance_hub_does_not_source_mine_from_the_thin_status_summary():
    src = _read("js/alliance_hub.js")
    body = _fn_body(src, "async function openAllianceHubModal()")
    assert "st.alliance" not in body, (
        "regression: openAllianceHubModal must not source `mine` from "
        "status.alliance — that's a thin summary (tag/name/role/"
        "members_count only, see status_cli.py) with no `members` array, "
        "so the roster section can never render"
    )


def test_open_alliance_hub_sources_mine_from_the_alliances_endpoint():
    src = _read("js/alliance_hub.js")
    body = _fn_body(src, "async function openAllianceHubModal()")
    assert "fetchMyAllianceDoc" in body, (
        "openAllianceHubModal must source `mine` from a helper that reads "
        "GET /api/game/alliances's `alliance` field — the only place the "
        "full member roster actually lives"
    )


def test_fetch_my_alliance_doc_reads_the_alliance_key_not_dead_ones():
    src = _read("js/alliance_hub.js")
    assert "async function fetchMyAllianceDoc()" in src
    body = _fn_body(src, "async function fetchMyAllianceDoc()")
    assert "d.alliance" in body.replace(" ", ""), (
        "fetchMyAllianceDoc must read the singular `alliance` key — the "
        "only key GET /api/game/alliances ever sets (service.py:5047)"
    )


def test_alliance_hub_member_rows_use_the_flat_id_list_plus_members_map():
    src = _read("js/alliance_hub.js")
    body = _fn_body(src, "function allianceHubBodyHtml(")
    # backend's alliance.members is a flat list of player-id strings
    # (service.py:5071), never objects — role lives in members_map keyed
    # by pid (service.py:5055-5070).
    assert "members_map" in body, (
        "regression: alliance member rows must resolve role via "
        "mine.members_map[pid] — mine.members is a flat list of id "
        "strings, not a list of {player_id, role} objects"
    )
