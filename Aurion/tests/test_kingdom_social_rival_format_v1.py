"""kingdomHubOpenSocial() leaked a raw object into player-facing text.

js/kingdom_hub.js:123 did `const rival=soc.rival_nearby?String(soc.rival_nearby):"";`.
game/mvp/social_surface_v1.py:139/162 sets `rival_nearby` to the dict returned
by `_nearest_rival()` — `{"player_id", "village_id", "distance", "power"}` —
never a string. `String({...})` yields the literal text "[object Object]".

Found live: booting the real preview stack (port 8099), opening the Kingdom
Hub's Social card with a rival village present in the world (a normal,
common state — any populated world has other villages) rendered
"Rival nearby on the map: [object Object]" in the modal body.

Fixed by formatting rival.player_id + rival.distance through a proper i18n
template instead of stringifying the whole object.

Static source + i18n contract only.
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


def test_social_modal_does_not_stringify_the_raw_rival_object():
    src = _read("js/kingdom_hub.js")
    body = _fn_body(src, "function kingdomHubOpenSocial()")
    assert "String(soc.rival_nearby)" not in body, (
        "regression: kingdomHubOpenSocial stringifies the whole rival_nearby "
        "object again — social_surface_v1.py's rival_nearby is a dict "
        "({player_id,village_id,distance,power}), never a string; "
        "String(dict) renders the literal text \"[object Object]\" to players"
    )


def test_social_modal_reads_rival_player_and_distance_fields():
    src = _read("js/kingdom_hub.js")
    body = _fn_body(src, "function kingdomHubOpenSocial()").replace(" ", "")
    assert ".player_id" in body
    assert ".distance" in body
    assert 'social.rivalNearDetail"' in body


def test_social_rival_detail_i18n_key_exists_both_locales():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    key = "social.rivalNearDetail"
    assert f'"{key}"' in en, f"en.js missing {key}"
    assert f'"{key}"' in cs, f"cs.js missing {key}"
    # must carry both interpolated params, not a bare label (that was the bug class)
    en_line = en.split(f'"{key}"')[1].split("\n")[0]
    assert "{player}" in en_line
    assert "{n}" in en_line
