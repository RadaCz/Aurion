from __future__ import annotations

from pathlib import Path


def _read_text(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_release_root_has_minimal_entrypoints() -> None:
    root = Path(__file__).resolve().parents[1]

    for fname in ["ENV_CHECK.cmd", "RUN.cmd", "VERIFY.cmd", "README.md", "AURION_INDEX.md"]:
        assert (root / fname).exists(), f"missing {fname} at repo root"


def test_run_cmd_dispatches_to_windows_scripts() -> None:
    root = Path(__file__).resolve().parents[1]
    txt = _read_text(root / "cmd_legacy" / "RUN.cmd").lower()

    assert "scripts\\windows\\run_play.cmd" in txt
    assert "scripts\\windows\\run_open_beta.cmd" in txt
    assert "scripts\\windows\\run_game_stack.cmd" in txt
    assert "scripts\\windows\\run_web_stack.cmd" in txt


def test_verify_cmd_invokes_verify_py() -> None:
    root = Path(__file__).resolve().parents[1]
    txt = _read_text(root / "cmd_legacy" / "VERIFY.cmd").lower()
    assert "verify.py" in txt
