"""R16 BLOK A4 — hard cap on gate tools (STOP-rule: 54).

TECH_DEBT.md #2 + #7: gate tool pyramid keeps compounding (45 → 54
across 3 days pre-R16). Owner rule: "STOP-pravidlo: gate tools je 54
— nový smí vzniknout jen výměnou za zrušený."

This test asserts `len(glob('tools/*gate*.py')) <= 54`. When the cap
would be broken by a new gate, the slice MUST remove another first
(SPRAWL_CLEANUP process). This is a hard budget, not a warning.

The cap can be RAISED only by a deliberate owner-approved commit that
edits this constant AND documents why in DECISIONS.md.
"""

from __future__ import annotations

from pathlib import Path

import pytest

GATE_TOOLS_CAP = 54  # R16 BLOK A4 hard cap; raise only with DECISIONS.md entry

TOOLS_DIR = Path(__file__).resolve().parents[1] / "tools"


@pytest.mark.t0
@pytest.mark.hygiene
def test_r16_gate_tools_at_or_below_cap_v1() -> None:
    """Hard budget: `tools/*gate*.py` count ≤ GATE_TOOLS_CAP.

    When adding a new gate that would break the cap, remove an
    existing one in the SAME slice (SPRAWL_CLEANUP process — grep
    proof that no aggregator imports it, then delete tool + its
    RUN cmd + its test as one vertical slice). Raising the cap
    requires a DECISIONS.md entry explaining WHY the strategy of
    thinning aggregators is being reversed."""
    gate_paths = sorted(TOOLS_DIR.glob("*gate*.py"))
    n = len(gate_paths)
    assert n <= GATE_TOOLS_CAP, (
        f"R16-A4 FAIL: gate tools count {n} exceeds cap {GATE_TOOLS_CAP}. "
        f"Owner rule (STOP-pravidlo): a new gate must land as a REPLACEMENT "
        f"for an existing one, not an addition. Options:\n"
        f"  1. Remove an existing gate tool via SPRAWL_CLEANUP (preferred).\n"
        f"  2. Rename the cap constant in this file WITH a DECISIONS.md entry\n"
        f"     explaining why the thinning strategy is being reversed.\n"
        f"New gate tool(s) since cap set at {GATE_TOOLS_CAP}:\n"
        + "\n".join(f"  {p.name}" for p in gate_paths[-3:])
    )
