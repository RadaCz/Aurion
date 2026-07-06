from __future__ import annotations
import pytest

pytestmark = [pytest.mark.t0, pytest.mark.smoke, pytest.mark.gate]

def test_release_gate_smoke_ok() -> None:
    from tools.release_gate import main

    # No args => lightweight gate only.
    import sys

    old = list(sys.argv)
    try:
        sys.argv = ["release_gate"]
        rc = int(main())
    finally:
        sys.argv = old

    assert rc == 0
