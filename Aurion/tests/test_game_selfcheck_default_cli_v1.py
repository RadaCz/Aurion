"""game_selfcheck must succeed with the DEFAULT CLI (no --workdir).

Regression for P0.1: `python -m tools.game_selfcheck` defaulted to examples/game_workdir
(inside the repo root) and failed with "Refusing to write inside repo root". The runbook
command must work exactly as written. The default workdir now lives OUTSIDE the repo.
"""

from pathlib import Path

from tools.game_selfcheck import main, _default_workdir, _is_inside_repo_root, _repo_root


def test_default_workdir_is_outside_repo_root():
    wd = _default_workdir()
    assert not _is_inside_repo_root(wd), f"default workdir must be outside the repo root, got {wd}"


def test_game_selfcheck_default_cli_runs():
    # The exact runbook invocation (no --workdir): must exit 0.
    rc = main(["--ticks", "2"])
    assert rc == 0, "tools.game_selfcheck must exit 0 with the default (out-of-repo) workdir"


def test_repo_root_workdir_is_rejected_without_override():
    # Passing a workdir inside the repo root fails fast (rc=2) unless --allow-repo-workdir.
    inside = str(_repo_root() / "examples" / "game_workdir_guard_probe")
    rc = main(["--workdir", inside, "--ticks", "1"])
    assert rc == 2, "a repo-root --workdir must be rejected with rc=2 unless --allow-repo-workdir is set"
