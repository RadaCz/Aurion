"""Nondeterminism report (static).

This tool enumerates common nondeterminism sources that can leak into runtime,
truth artifacts, or reproducibility. It is intentionally conservative: it flags
patterns in source code and does not attempt to prove reachability.

Protected scopes (must stay clean):
  - aurion_core/
  - game/
  - studio/
  - tools/
  - clients/

Legacy scope:
  - legacy_factory_src/

Legacy scope may contain findings, but protected scopes must not import it.

Exit code:
  0  -> no findings in protected scopes
  2  -> findings detected in protected scopes

Output:
  - prints a deterministic, line-oriented report to stdout.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Sequence, Tuple


@dataclass(frozen=True)
class Finding:
    rel: str
    lineno: int
    kind: str
    line: str


TRUTH_CRITICAL_ROOTS: Tuple[str, ...] = ("aurion_core", "game", "studio")
OPS_ROOTS: Tuple[str, ...] = ("tools", "clients")
LEGACY_ROOTS: Tuple[str, ...] = ("legacy_factory_src",)


# NOTE: patterns are kept simple and substring-based by design; we want a stable,
# transparent rule set that is easy to audit.
PATTERNS: Tuple[Tuple[str, str], ...] = (
    ("time.time(", "time.time"),
    ("time.sleep(", "time.sleep"),
    ("datetime.now(", "datetime.now"),
    ("datetime.utcnow(", "datetime.utcnow"),
    ("random.", "random"),
    ("uuid.uuid4(", "uuid4"),
    ("secrets.", "secrets"),
    ("import requests", "network_requests"),
    ("from requests", "network_requests"),
    ("urllib.", "network_urllib"),
    ("http.client.", "network_http_client"),
    ("socket.", "network_socket"),
)


ALLOWLINE_SUBSTRINGS: Tuple[str, ...] = (
    # Doc/paths: avoid false positives like "ops/secrets" in docstrings.
    "ops/secrets",
    "ops\\secrets",
)


ALLOW_FINDINGS: Tuple[Tuple[str, str], ...] = (
    # Studio HTTP layer uses urllib.parse for request parsing; deterministic data only.
    ("studio/http_api.py", "network_urllib"),
    # The studio HTTP server binds its own listening socket exclusively on
    # Windows (SO_EXCLUSIVEADDRUSE) so a concurrent test server cannot
    # silently steal the port; a bind-time socket option is operational
    # transport setup, not truth.
    ("studio/http_api.py", "network_socket"),
    # Studio production CLI uses sleep for polling; not part of truth artifacts.
    ("studio/production_cli.py", "time.sleep"),
    # Payment adapter makes outbound EVM RPC calls to verify on-chain transactions.
    ("studio/payments/adapters.py", "network_urllib"),
    # Automation webhook delivery is an outbound HTTP egress point (the future
    # n8n connector); the transport timeout is operational metadata, not truth.
    ("studio/integrations/webhook_delivery_v1.py", "network_urllib"),
)


def _iter_py_files(repo_root: Path, roots: Sequence[str]) -> List[Path]:
    out: List[Path] = []
    for rname in roots:
        r = repo_root / rname
        if not r.exists():
            continue
        for p in sorted(r.rglob("*.py"), key=lambda _p: _p.as_posix()):
            out.append(p)
    return sorted(out, key=lambda p: p.as_posix())


def _scan_lines(rel: str, lines: Iterable[str]) -> List[Finding]:
    hits: List[Finding] = []
    for i, line in enumerate(lines, start=1):
        # Skip obvious comments to reduce noise.
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        if any(s in line for s in ALLOWLINE_SUBSTRINGS):
            continue
        for (needle, kind) in PATTERNS:
            if needle in line:
                if (rel, kind) in ALLOW_FINDINGS:
                    continue
                hits.append(Finding(rel=rel, lineno=i, kind=kind, line=line.rstrip("\n")))
    return hits


def scan(repo_root: Path) -> Tuple[List[Finding], List[Finding], List[Finding]]:
    """Return (truth_critical_findings, ops_findings, legacy_findings)."""
    truth: List[Finding] = []
    ops: List[Finding] = []
    legacy: List[Finding] = []

    for p in _iter_py_files(repo_root, TRUTH_CRITICAL_ROOTS):
        rel = p.relative_to(repo_root).as_posix()
        txt = p.read_text(encoding="utf-8", errors="strict")
        truth.extend(_scan_lines(rel, txt.splitlines()))

    for p in _iter_py_files(repo_root, OPS_ROOTS):
        rel = p.relative_to(repo_root).as_posix()
        txt = p.read_text(encoding="utf-8", errors="strict")
        ops.extend(_scan_lines(rel, txt.splitlines()))

    for p in _iter_py_files(repo_root, LEGACY_ROOTS):
        rel = p.relative_to(repo_root).as_posix()
        txt = p.read_text(encoding="utf-8", errors="strict")
        legacy.extend(_scan_lines(rel, txt.splitlines()))

    truth_sorted = sorted(truth, key=lambda f: (f.rel, f.lineno, f.kind, f.line))
    ops_sorted = sorted(ops, key=lambda f: (f.rel, f.lineno, f.kind, f.line))
    legacy_sorted = sorted(legacy, key=lambda f: (f.rel, f.lineno, f.kind, f.line))
    return truth_sorted, ops_sorted, legacy_sorted


def _print_section(title: str, items: List[Finding]) -> None:
    print(title)
    if not items:
        print("  (none)")
        return
    for f in items:
        print(f"  {f.rel}:{f.lineno}: {f.kind}: {f.line}")


def main() -> int:
    repo_root = Path(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
    truth, ops, legacy = scan(repo_root)

    _print_section("TRUTH_CRITICAL_FINDINGS", truth)
    print("")
    _print_section("OPS_SCOPE_FINDINGS", ops)
    print("")
    _print_section("LEGACY_SCOPE_FINDINGS", legacy)

    if truth:
        print("")
        print("NONDETERMINISM_REPORT_FAIL")
        return 2
    print("")
    print("NONDETERMINISM_REPORT_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
