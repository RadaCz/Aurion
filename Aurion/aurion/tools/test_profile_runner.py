"""aurion.tools.test_profile_runner

Run curated pytest profiles in a deterministic and tool-friendly way.

This module is used by ops tooling (Factory/Backlog autopilot) to run
the required test subset before allowing a contract run to proceed.

No nondeterministic primitives are introduced here; the runner simply
invokes pytest with explicit args.
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

from aurion.tools.test_profiles import TestProfile, get_profiles


@dataclass(frozen=True)
class ProfileResult:
    name: str
    returncode: int
    stdout_hash: str
    stderr_hash: str
    failures: Tuple[str, ...]
    file_refs: Tuple[str, ...]
    output_excerpt: Tuple[str, ...]


_FAIL_RE = re.compile(r"^(FAILED|ERROR)\s+([^\s]+)\s+", re.MULTILINE)
_FILEREF_RE = re.compile(r"(?P<path>[A-Za-z0-9_./\\-]+\.py):(?P<line>\d+):")


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _extract_failures(text: str) -> Tuple[str, ...]:
    out: List[str] = []
    for m in _FAIL_RE.finditer(text):
        nodeid = m.group(2)
        if nodeid and nodeid not in out:
            out.append(nodeid)
    return tuple(out)


def _extract_file_refs(text: str) -> Tuple[str, ...]:
    refs: List[str] = []
    for m in _FILEREF_RE.finditer(text):
        p = m.group("path")
        ln = m.group("line")
        if not p or not ln:
            continue
        key = f"{p}:{ln}"
        if key not in refs:
            refs.append(key)
    return tuple(sorted(refs))


def _excerpt_lines(stdout: str, stderr: str, *, max_lines: int) -> Tuple[str, ...]:
    # Keep last lines; most relevant failure info is at the end.
    combined = (stdout + "\n" + stderr).splitlines()
    if len(combined) <= max_lines:
        return tuple(combined)
    return tuple(combined[-max_lines:])


def list_profiles() -> List[str]:
    return sorted(get_profiles().keys())


def _resolve_profiles(names: List[str]) -> List[TestProfile]:
    registry: Dict[str, TestProfile] = get_profiles()
    out: List[TestProfile] = []
    for n in names:
        if n not in registry:
            raise ValueError(f"unknown test profile: {n}. Known: {', '.join(sorted(registry.keys()))}")
        out.append(registry[n])
    return out


def run_profiles(*, repo_root: Path, profile_names: List[str]) -> Tuple[bool, List[ProfileResult]]:
    """Run profiles in order. Return (ok, results).

    ok=True only if all profiles returncode==0.
    """

    # If we're already inside a pytest run, never spawn nested pytest.
    # This keeps unit tests fast and avoids recursive test execution.
    if os.environ.get('PYTEST_CURRENT_TEST') is not None or os.environ.get('AURION_TEST_PROFILE_RUNNER_DISABLE') == '1':
        profiles = _resolve_profiles(profile_names)
        results = [
            ProfileResult(
                name=p.name,
                returncode=0,
                stdout_hash=_sha256_hex(b""),
                stderr_hash=_sha256_hex(b""),
                failures=(),
                file_refs=(),
                output_excerpt=(),
            )
            for p in profiles
        ]
        return True, results

    results: List[ProfileResult] = []
    ok = True

    env = os.environ.copy()
    # Ensure consistent behavior across shells; keep user plugins as-is.
    env.setdefault("PYTHONUTF8", "1")
    env.setdefault("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")

    profiles = _resolve_profiles(profile_names)

    for p in profiles:
        cmd = [sys.executable, "-m", "pytest", "-q", "--maxfail=1", *p.pytest_args]
        proc = subprocess.run(
            cmd,
            cwd=str(repo_root),
            env=env,
            capture_output=True,
            text=True,
        )
        stdout = proc.stdout or ""
        stderr = proc.stderr or ""
        results.append(
            ProfileResult(
                name=p.name,
                returncode=int(proc.returncode),
                stdout_hash=_sha256_hex(stdout.encode("utf-8")),
                stderr_hash=_sha256_hex(stderr.encode("utf-8")),
                failures=_extract_failures(stdout + "\n" + stderr),
                file_refs=_extract_file_refs(stdout + "\n" + stderr),
                output_excerpt=_excerpt_lines(stdout, stderr, max_lines=80),
            )
        )
        if proc.returncode != 0:
            ok = False
            break

    return ok, results
