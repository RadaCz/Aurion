from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Set, Tuple

import pytest
pytestmark = [pytest.mark.t0, pytest.mark.hygiene]

def _read_text(p: Path) -> str:
    return p.read_text(encoding="utf-8")

def _markers_in_text(txt: str) -> Set[str]:
    return set(re.findall(r"pytest\.mark\.([a-zA-Z0-9_]+)", txt))

def test_test_file_name_implies_required_markers() -> None:
    """Prevent misleading test names.

    Contract (strict):
    - If a file name contains `_smoke`, it MUST carry marker `smoke`.
    - If a file name contains `_determinism`, it MUST carry marker `determinism`.
    - If a file name contains `_e2e`, it MUST carry marker `e2e` (or `smoke` or `t1`).
    - If a file name contains `_longrun`, it MUST carry marker `longrun`.
    - If a file name starts with `test_game_api_` OR contains `_api_`, it MUST carry marker `api`.

    Notes:
    - UI is intentionally not inferred from substring `ui` because it appears inside many unrelated words.
    """

    root = Path(__file__).resolve().parent
    offenders: List[str] = []

    for p in sorted(root.glob("test_*.py")):
        if p.name in {"test_test_naming_contract.py"}:
            continue
        name = p.name
        lower = name.lower()
        txt = _read_text(p)
        marks = _markers_in_text(txt)

        def require(mark: str) -> None:
            if mark not in marks:
                offenders.append(f"{name}: missing marker '{mark}'")

        if "_smoke" in lower:
            require("smoke")

        if "determinism" in lower:
            require("determinism")

        if "_longrun" in lower:
            require("longrun")

        if "_e2e" in lower:
            if not ({"e2e", "smoke", "t1"} & marks):
                offenders.append(f"{name}: missing marker 'e2e' (or smoke/t1)")

        if lower.startswith("test_game_api_") or "_api_" in lower:
            require("api")


def test_smoke_lane_is_fast_lane() -> None:
    """Prevent misleading smoke marking.

    Contract (strict):
    - Every file that carries marker `smoke` MUST also carry marker `t0` or `t1`.

    Rationale:
    - Smoke is used for fast sanity checks.
    - Heavy/soak tests must live outside smoke lane (t2/longrun/etc.).
    """

    root = Path(__file__).resolve().parent
    offenders: List[str] = []

    for p in sorted(root.glob("test_*.py")):
        if p.name in {"test_test_naming_contract.py"}:
            continue
        txt = _read_text(p)
        marks = _markers_in_text(txt)
        if "smoke" in marks and not ({"t0", "t1"} & marks):
            offenders.append(f"{p.name}: smoke without t0/t1")

    assert offenders == [], "\n".join(offenders)
