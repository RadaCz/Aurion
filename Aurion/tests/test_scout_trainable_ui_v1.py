"""Scout is trainable in the Army/Barracks UI (Brief A).

Scouting requires scouts (scout_ops_v1), but scout was missing from the training
UI — so scouting was blind. Scout must appear in both training surfaces (the
barracks modal and the Army roster), gated by barracks>=1, with the train queue
labelling it correctly. Backend already trains scouts.

Static source + i18n contract (aurion_web/).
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


def test_scout_unlock_is_barracks_gated():
    src = _read("js/army.js")
    assert "function scoutUnlocked" in src
    body = _fn_body(src, "function scoutUnlocked")
    assert "barracks" in body


def test_scout_in_barracks_modal_train_list():
    src = _read("js/army.js")
    body = _fn_body(src, "function renderBarracksModalBody")
    assert 'k:"scout"' in body, "scout must be a trainable unit in the barracks modal"
    assert "army.scout" in body


def test_scout_in_army_roster():
    src = _read("js/army.js")
    # the roster entry is the one carrying a roleKey, gated by scoutUnlocked()
    assert 'roleKey:"army.scoutRole"' in src, "scout must appear in the Army roster with its role"
    assert "scoutUnlocked()" in src, "scout roster entry gated by scoutUnlocked"


def test_train_queue_labels_scout():
    src = _read("js/army.js")
    # a queued scout must not be mislabelled as militia
    assert 'unit==="scout"' in src and "army.scout" in src


def test_scout_ui_i18n_parity():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("army.scout", "army.scoutRole"):
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"
