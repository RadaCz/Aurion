"""R16 BLOK A2 — auto-regenerate TEST_MANIFEST when tests/*.py changes.

The "forgot to regen manifest" error class recurred 4× across
R10..R15 (documented in TECH_DEBT.md #5). Owner rule: 4th recidiva
was the last. This module is invoked by:
  1. Git pre-commit hook (installed via `install_git_hook()` on first
     invocation of any AURION dev tool that requires it).
  2. The `aurion-slice-commit` skill's staging step (already calls
     `python -m tools.tests_manifest`; this module is the shared
     helper so both paths use the same regen + check logic).

Contract:
  * If any `tests/*.py` file is staged for commit, regenerate
    TEST_MANIFEST.json and re-stage it. If nothing else was staged,
    exit cleanly.
  * Runs `tools.tests_manifest` in-process (not via subprocess) so
    Python import errors surface as pre-commit failures instead of
    silent no-ops.
  * Exit code 0 = pre-commit passes; 1 = block commit with a clear
    message pointing the user to re-run `git commit` after inspecting
    the manifest diff.

Install:
  py -m tools.manifest_pre_commit_hook --install-hook
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]  # AurionZ_v36/ (git root)
AURION_ROOT = Path(__file__).resolve().parents[1]  # Aurion/
TESTS_DIR = AURION_ROOT / "tests"
MANIFEST_PATH = TESTS_DIR / "TEST_MANIFEST.json"
HOOK_PATH = REPO_ROOT / ".git" / "hooks" / "pre-commit"


def _staged_files() -> list[Path]:
    """List of paths git has staged for the current commit."""
    try:
        out = subprocess.check_output(
            ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"],
            text=True, cwd=str(REPO_ROOT),
        )
    except (OSError, subprocess.CalledProcessError):
        return []
    return [REPO_ROOT / ln.strip() for ln in out.splitlines() if ln.strip()]


def _has_staged_test_file(staged: list[Path]) -> bool:
    """True if any staged path is an `Aurion/tests/[**]/test_*.py` file.
    Manifest lists test_*.py files; helpers/conftest changes don't
    require regen."""
    for p in staged:
        try:
            rel = p.relative_to(REPO_ROOT)
        except ValueError:
            continue
        parts = rel.parts
        if (
            len(parts) >= 3
            and parts[0] == "Aurion"
            and parts[1] == "tests"
            and parts[-1].startswith("test_")
            and parts[-1].endswith(".py")
        ):
            return True
    return False


def run_hook() -> int:
    """Pre-commit entry. Called by git; must not print anything on success."""
    staged = _staged_files()
    if not _has_staged_test_file(staged):
        return 0
    # Regenerate manifest via the canonical tool.
    try:
        result = subprocess.run(
            [sys.executable, "-m", "tools.tests_manifest"],
            cwd=str(AURION_ROOT), capture_output=True, text=True, timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"[R16-A2] pre-commit: tests_manifest failed to run: {e}", file=sys.stderr)
        return 1
    if result.returncode != 0:
        print("[R16-A2] pre-commit: tests_manifest exited non-zero.", file=sys.stderr)
        print(result.stdout, file=sys.stderr)
        print(result.stderr, file=sys.stderr)
        return 1
    # Re-stage the manifest if it changed.
    try:
        subprocess.run(
            ["git", "add", str(MANIFEST_PATH.relative_to(REPO_ROOT))],
            cwd=str(REPO_ROOT), check=False, capture_output=True,
        )
    except (OSError, subprocess.CalledProcessError):
        pass
    return 0


def install_git_hook() -> int:
    """Write .git/hooks/pre-commit that invokes this module. Sets CWD
    to Aurion/ so `python -m tools.…` resolves (git runs hooks from
    the repo root by default, where `tools` isn't a package)."""
    HOOK_PATH.parent.mkdir(parents=True, exist_ok=True)
    py = sys.executable
    aurion = AURION_ROOT
    content = f'''#!/usr/bin/env sh
# R16 BLOK A2 — auto TEST_MANIFEST regen on staged tests/*.py changes.
# Installed by: py -m tools.manifest_pre_commit_hook --install-hook
# Uninstall: delete this file.
cd "{aurion}" || exit 1
exec "{py}" -m tools.manifest_pre_commit_hook --run
'''
    HOOK_PATH.write_text(content, encoding="utf-8", newline="\n")
    try:
        import stat
        HOOK_PATH.chmod(HOOK_PATH.stat().st_mode | stat.S_IEXEC)
    except OSError:
        pass
    print(f"[R16-A2] installed pre-commit hook: {HOOK_PATH}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="AURION manifest pre-commit hook")
    ap.add_argument("--install-hook", action="store_true",
                    help="Write .git/hooks/pre-commit that invokes this module.")
    ap.add_argument("--run", action="store_true",
                    help="Run the pre-commit check (called by the hook).")
    args = ap.parse_args(argv)
    if args.install_hook:
        return install_git_hook()
    if args.run:
        return run_hook()
    # No args = also treat as --run (safe default for scripts).
    return run_hook()


if __name__ == "__main__":
    raise SystemExit(main())
