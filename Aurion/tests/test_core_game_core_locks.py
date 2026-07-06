from __future__ import annotations

import re
from pathlib import Path


def test_canon_game_core_exists_and_has_hard_limits():
    p = Path("game/CANON_GAME_CORE.md")
    assert p.exists(), "CANON_GAME_CORE.md must exist"
    txt = p.read_text(encoding="utf-8")
    assert "Hard Limits (LOCKED)" in txt
    assert "No RNG without a seed" in txt
    assert "No battle without a replay" in txt


def test_combat_mvp_is_locked_constant():
    from game.mvp.combat_mvp import COMBAT_MVP_LOCKED

    assert COMBAT_MVP_LOCKED is True


def test_no_obvious_nondeterminism_in_game_mvp_sources():
    """Guardrail: avoid obvious nondeterminism sources in MVP runtime.

    This is not meant to be perfect, just to prevent accidental slips.
    """
    roots = [Path("game/mvp"), Path("game")]
    suspect = re.compile(r"\b(datetime\.now|datetime\.utcnow|time\.time\(|random\.|uuid4\(|secrets\.|hash\()")
    for root in roots:
        for p in root.rglob("*.py"):
            txt = p.read_text(encoding="utf-8", errors="ignore")
            # allow time.time() in non-MVP runtime tooling if ever needed; for now, keep it out entirely.
            assert not suspect.search(txt), f"Possible nondeterminism in {p}"
