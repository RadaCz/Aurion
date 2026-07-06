from __future__ import annotations
import pytest

pytestmark = [pytest.mark.studio]

from pathlib import Path

def test_studio_is_locked_marker_present():
    """Studio lock is enforced via a marker file.

    This mirrors core lock behavior: once present, Studio should be treated as read-only
    except for bugfixes required to keep the lock gates passing.
    """
    root = Path(__file__).resolve().parents[1]
    marker = root / "studio" / "STUDIO_LOCKED.md"
    assert marker.exists(), f"Missing Studio lock marker: {marker}"
    assert marker.exists(), f"Missing Studio lock marker: {marker}"
