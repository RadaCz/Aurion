from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, Iterable, List

from .errors import AurionError


FORBIDDEN_PATTERNS: Dict[str, re.Pattern] = {
    "nondeterminism_time": re.compile(r"\b(time\.time\(|datetime\.now|datetime\.utcnow)\b"),
    "nondeterminism_random": re.compile(r"\b(random\.|secrets\.|uuid4\()\b"),
    "nondeterminism_hash": re.compile(r"\bhash\(\s*[^)]*\)"),
    "try_except_continue": re.compile(r"except[^\n]*:\s*(pass|continue)\b"),
    "mock_in_core": re.compile(r"\bmock\b", re.IGNORECASE),
    "override_verdict": re.compile(r"\boverride\s+verdict\b", re.IGNORECASE),
    "just_once": re.compile(r"\bjen\s+tentokr[áa]t\b", re.IGNORECASE),
}


def scan_forbidden_patterns(paths: Iterable[Path]) -> List[str]:
    findings: List[str] = []
    for p in paths:
        if not p.exists() or not p.is_file():
            continue
        txt = p.read_text(encoding="utf-8", errors="ignore")
        for key, rx in FORBIDDEN_PATTERNS.items():
            if rx.search(txt):
                findings.append(f"{p.as_posix()}:{key}")
    return findings


def assert_no_forbidden_patterns(paths: Iterable[Path]) -> None:
    findings = scan_forbidden_patterns(paths)
    if findings:
        raise AurionError(f"Forbidden pattern detected: {findings}")
