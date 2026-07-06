"""custom_ai generator fail-soft + transparency hardening (P0.10).

- no ANTHROPIC_API_KEY            -> deterministic scaffold, ai_mode.json = "deterministic_fallback"
- key set but `anthropic` missing -> explicit ai_config_error (NOT a silent half order)
- every custom_ai deliverable stamps ai_mode.json so the UI can show an honest "AI mode" badge.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from studio.generators import _gen_custom_ai, _custom_ai_mode


def test_mode_resolution():
    assert _custom_ai_mode("")[0] == "deterministic_fallback"


def test_no_key_writes_deterministic_fallback_marker(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    files = _gen_custom_ai(tmp_path, {"description": "A CSV to JSON tool"})
    assert any("ai_mode.json" in f for f in files)
    am = json.loads((tmp_path / "ai_mode.json").read_text(encoding="utf-8"))
    assert am["ai_mode"] == "deterministic_fallback"
    assert am["schema"] == "ai_mode_v1"


def test_key_present_but_anthropic_missing_is_config_error(tmp_path: Path, monkeypatch):
    # Key set, but importing anthropic fails -> the runtime can't do live AI.
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-fake-for-test")
    monkeypatch.setitem(sys.modules, "anthropic", None)  # makes `import anthropic` raise ImportError
    assert _custom_ai_mode("sk-fake-for-test")[0] == "config_error"
    with pytest.raises(RuntimeError, match="ai_config_error"):
        _gen_custom_ai(tmp_path, {"description": "A CSV to JSON tool"})
    # And it must NOT have silently produced a half deliverable.
    assert not (tmp_path / "ai_mode.json").exists()
