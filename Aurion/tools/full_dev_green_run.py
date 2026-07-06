from __future__ import annotations

import argparse
import shlex
import subprocess
import sys
from pathlib import Path


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description=(
            'Local convenience: optional pytest junitxml -> import status evidence -> run scoreboard_verify (dev)'
        )
    )
    p.add_argument('--work-root', required=True, help='Work root (e.g. _aurion_work_root)')
    p.add_argument('--seed', type=int, default=1, help='Deterministic seed forwarded to scoreboard_verify')
    p.add_argument(
        '--run-pytest',
        action='store_true',
        help='If set, run pytest and write junitxml into work_root/.aurion/status/pytest_fullrun.junit.xml',
    )
    p.add_argument(
        '--pytest-args',
        default='',
        help='Extra args forwarded to pytest (space-separated). Example: "-q -k smoke"',
    )
    p.add_argument(
        '--junit-path',
        default='',
        help=(
            'JUnit XML path. If omitted, defaults to work_root/.aurion/status/pytest_fullrun.junit.xml. '
            'When --run-pytest is set, this path is used as output target.'
        ),
    )
    return p.parse_args()


def _default_junit_path(work_root: Path) -> Path:
    return work_root / '.aurion' / 'status' / 'pytest_fullrun.junit.xml'


def _run_pytest(*, junit_path: Path, extra_args: str) -> int:
    junit_path.parent.mkdir(parents=True, exist_ok=True)

    cmd = [sys.executable, '-m', 'pytest', '--junitxml', str(junit_path)]
    extra = str(extra_args or '').strip()
    if extra:
        cmd.extend(shlex.split(extra))

    proc = subprocess.run(cmd, check=False)
    return int(proc.returncode)


def _run_import(*, work_root: Path, junit_path: Path) -> int:
    cmd = [
        sys.executable,
        '-m',
        'tools.pytest_fullrun_junit_import',
        '--work-root',
        str(work_root),
        '--junit-path',
        str(junit_path),
    ]
    proc = subprocess.run(cmd, check=False)
    return int(proc.returncode)


def _run_scoreboard(*, work_root: Path, seed: int) -> int:
    cmd = [
        sys.executable,
        '-m',
        'tools.scoreboard_verify',
        '--work-root',
        str(work_root),
        '--seed',
        str(int(seed)),
        '--mode',
        'dev',
    ]
    proc = subprocess.run(cmd, check=False)
    return int(proc.returncode)


def main() -> int:
    args = _parse_args()
    work_root = Path(args.work_root).resolve()

    junit_path_s = str(args.junit_path or '').strip()
    junit_path = Path(junit_path_s).resolve() if junit_path_s else _default_junit_path(work_root)

    if bool(args.run_pytest):
        rc = _run_pytest(junit_path=junit_path, extra_args=str(args.pytest_args or ''))
        if rc != 0:
            # Do not import or run scoreboard if pytest itself failed.
            return rc

    # Import is idempotent and deterministically writes the status evidence.
    rc_import = _run_import(work_root=work_root, junit_path=junit_path)
    if rc_import != 0:
        return rc_import

    return _run_scoreboard(work_root=work_root, seed=int(args.seed))


if __name__ == '__main__':
    raise SystemExit(main())
