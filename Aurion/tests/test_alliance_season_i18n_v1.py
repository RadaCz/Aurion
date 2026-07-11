"""alliance_season_surface_v1 emitted hardcoded Czech text, same bug class as
economy_pressure_v1/social_surface_v1/governance_surface_v1 (see the sibling
test_*_i18n_v1.py files this session).

Two distinct gaps found:

1. `headline` is built by concatenating multiple Czech sentence fragments
   ("Sezona {id}", "zbyva {n} ticku", "Pozice #{n}", ...). The PRIMARY
   consumer (js/shell_rails.js compactSeasonStripHtml) already rebuilds an
   equivalent headline client-side from the raw fields (season_id,
   ticks_left, rank, rank_delta_today) using EXISTING i18n keys
   (season.id/ticksLeft/rank/rankUp/rankDown) — it never reads the raw
   `headline` string except as a last-resort empty-state fallback. But
   js/attention.js's renderSeasonAllianceSurface (#seasonStrip) reads
   `ss.headline` directly as its PRIMARY text with no client rebuild — a
   real, reachable leak. Fixed by giving attention.js the same client-side
   rebuild shell_rails.js already has (no new backend keys needed for this
   part — the i18n keys already exist and are already used correctly
   elsewhere in this same codebase).

2. `alliance_join.label`/`.detail` were pre-formatted Czech strings
   ("Připoj se k [{tag}]", "Založ první alianci", ...), rendered via
   resolveLabel(join) (attention.js, shell_rails.js) which already checks
   for label_key — just never got one from the backend. Fixed with
   label_key/label_params + detail_key/detail_params, English SSOT
   fallback.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from game.mvp.alliance_season_surface_v1 import build_alliance_season_surface

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def _no_cz_diacritics(s: str) -> bool:
    return not any(ch in s for ch in "áčďéěíňóřšťúůýžÁČĎÉĚÍŇÓŘŠŤÚŮÝŽ")


def test_alliance_join_candidate_has_label_key_and_detail_key():
    doc = build_alliance_season_surface(
        "examples/game_workdir", player_id="p1", in_alliance=False, rank=3, raids_won=2,
    )
    join = doc["alliance_join"]
    assert join is not None
    assert join.get("label_key"), "alliance_join missing label_key"
    assert join.get("detail_key"), "alliance_join missing detail_key"
    assert _no_cz_diacritics(join["label"]), f"label must be English fallback: {join['label']!r}"
    assert _no_cz_diacritics(join["detail"]), f"detail must be English fallback: {join['detail']!r}"


def test_headline_english_fallback_no_diacritics():
    doc = build_alliance_season_surface(
        "examples/game_workdir", player_id="p1", in_alliance=False, rank=3, raids_won=2,
        season_id="S1", ticks_left=1000,
    )
    assert _no_cz_diacritics(doc["headline"] or ""), f"headline must be English fallback: {doc['headline']!r}"


def test_all_emitted_keys_exist_in_both_locales():
    doc = build_alliance_season_surface(
        "examples/game_workdir", player_id="p1", in_alliance=False, rank=3, raids_won=2,
    )
    join = doc["alliance_join"] or {}
    keys = {k for k in (join.get("label_key"), join.get("detail_key")) if k}
    assert keys
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in keys:
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"


def test_frontend_season_strip_rebuilds_headline_client_side():
    src = _read("js/attention.js")
    body = src.replace(" ", "")
    # regression guard: renderSeasonAllianceSurface must not trust the raw
    # backend headline string as primary text — rebuild from raw fields
    # via existing season.* keys, same pattern shell_rails.js already uses.
    assert "ss.season_id" in body and "season.id" in body, (
        "attention.js's season strip must rebuild the headline from "
        "ss.season_id/ticks_left/rank via season.* i18n keys, not trust "
        "the raw (Czech) ss.headline string directly"
    )
