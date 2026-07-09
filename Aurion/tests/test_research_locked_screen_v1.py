"""Research locked screen: one CTA, not a grey wall of locks (UI audit #16/#33).

Before a Research Lab exists the panel dumped the whole tech tree greyed out
with a tiny "needLab" hint — the audit's "biggest UI debt". New behaviour: no
lab -> a focused locked hero with a short teaser of what the lab unlocks and
ONE strong "Build Research Lab" CTA (routes to the village workshop/lab plot,
the same build entry renderLabSlotPreview uses). The full tree renders only
once the lab is built. Static contracts (house style for aurion_web modules).
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def _fn_body(src: str, name: str) -> str:
    """Slice from `function name(` to the next top-level `\\nfunction ` marker.

    Brace-matching is unreliable here because the bodies are full of template
    literals (`${...}`), so we cut on the next function declaration instead.
    """
    i = src.index("function " + name + "(")
    nxt = src.find("\nfunction ", i + 1)
    return src[i:] if nxt == -1 else src[i:nxt]


def test_locked_branch_returns_before_tree():
    body = _fn_body(_read("js/research.js"), "renderResearchPanel")
    # The no-lab branch must render the locked hero and RETURN — never fall
    # through to renderResearchTreeRows / renderResearchGraph (the grey wall).
    assert "researchLockedHtml" in body, "renderResearchPanel must delegate to the locked hero"
    assert "!rs.has_lab" in body.replace(" ", ""), "locked branch must be gated on has_lab"
    lock_idx = body.index("researchLockedHtml")
    tree_idx = body.find("renderResearchTreeRows")
    assert tree_idx == -1 or lock_idx < tree_idx, "locked hero must come before the tree render"
    # a return between the locked branch and any tree render
    assert "return panel" in body[lock_idx:], "locked branch must return the panel"


def test_locked_screen_single_build_lab_cta():
    src = _read("js/research.js")
    assert 'data-testid="research-locked-cta"' in src
    # exactly one gold CTA in the locked hero, wired to the village lab plot
    assert "btn gold" in _fn_body(src, "researchLockedHtml")
    assert "selectBuildingPlot('workshop')" in src or 'selectBuildingPlot("workshop")' in src
    assert "switchTab('village')" in src or 'switchTab("village")' in src


def test_locked_screen_teases_catalog_unlocks():
    src = _read("js/research.js")
    body = _fn_body(src, "researchLockedHtml")
    assert 'data-testid="research-locked-unlock"' in body
    # teasers come from the surface catalog (curated subset), not the full tree
    assert "catalog" in body


def test_locked_screen_i18n_keys_in_both_locales():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("research.lockedTitle", "research.lockedLead", "research.buildLabCta",
                "research.lockedUnlocksLabel"):
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"
