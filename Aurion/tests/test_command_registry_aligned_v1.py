"""Command registry must cover every apply_command branch in tick_runner."""

from __future__ import annotations

from pathlib import Path

from tools.command_registry_audit_v1 import implemented_command_types, missing_from_registry


def test_every_tick_runner_command_is_registered() -> None:
    missing = missing_from_registry()
    assert not missing, (
        "tick_runner implements commands not in COMMAND_SET — add CommandSpec entries:\n"
        + "\n".join(f"  {m}" for m in sorted(missing))
    )


def test_registry_has_substantial_coverage() -> None:
    impl = implemented_command_types()
    assert len(impl) >= 50, f"expected many command branches, got {len(impl)}"


def test_tick_runner_file_exists() -> None:
    p = Path(__file__).resolve().parents[1] / "game" / "mvp" / "tick_runner.py"
    assert p.exists()
