"""aurion.tools.gold_bootstrap

Create a deterministic bootstrap GOLD baseline in work_root.

Used when a patch-bearing run would be rejected only because gold_latest.json is
missing. Writes only to work_root (never to repo).

Constraints:
- No timestamps / uuid / random
- Deterministic ordering
- Ops JSON: sort_keys=True, ensure_ascii=False
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from aurion.tools.factory_autopilot_cli import _canonical_json_bytes, _sha256_hex
from aurion.tools.gold_freeze_snapshot import read_gold_latest, write_gold_bundle, write_gold_latest


def _normalize_scope_prefix(s: str) -> str:
    t = str(s).replace('\\', '/').strip()
    while t.startswith('./'):
        t = t[2:]
    while t.startswith('/'):
        t = t[1:]
    if not t.endswith('/'):
        t = t + '/'
    if '..' in t.split('/'):
        raise ValueError('scope prefix must not contain ..')
    return t


def _iter_scoped_files(repo_root: Path, scopes: Sequence[str]) -> List[str]:
    rr = repo_root.resolve()
    out: List[str] = []
    seen: set[str] = set()
    for raw in scopes:
        if not isinstance(raw, str) or not raw.strip():
            continue
        pref = _normalize_scope_prefix(raw)
        base = (rr / Path(pref)).resolve()
        # Stay inside repo_root
        try:
            _ = base.relative_to(rr)
        except ValueError:
            continue
        if not base.exists():
            continue
        if base.is_file():
            rel = base.relative_to(rr).as_posix()
            if rel not in seen:
                seen.add(rel)
                out.append(rel)
            continue
        for p2 in base.rglob('*'):
            if not p2.is_file():
                continue
            if '__pycache__' in p2.parts:
                continue
            rel = p2.relative_to(rr).as_posix()
            if rel not in seen:
                seen.add(rel)
                out.append(rel)
    out.sort()
    return out


def ensure_bootstrap_gold(*, work_root: Path, repo_root: Path, scopes: Sequence[str]) -> Optional[Dict[str, Any]]:
    """Ensure gold_latest exists; if missing, create a bootstrap GOLD bundle.

    Returns gold_latest dict after ensuring, or None if bootstrap couldn't be created.
    """
    latest = read_gold_latest(work_root)
    if latest is not None:
        return latest

    scope_list = [str(x) for x in scopes if isinstance(x, str) and x.strip()]
    if not scope_list:
        scope_list = ['aurion_core/']

    touched_files = _iter_scoped_files(repo_root, scope_list)
    if not touched_files:
        return None

    contract: Dict[str, Any] = {
        'goal': 'bootstrap_gold_baseline',
        'notes': {'scope': list(scope_list), 'bootstrap': True},
        'forbidden': [],
        'required_tests': [],
        'success_criteria': [],
        'constraints': {'no_nondeterminism': True},
    }
    contract_hash = _sha256_hex(_canonical_json_bytes(contract))
    work_item_hash = _sha256_hex(_canonical_json_bytes({'goal': 'bootstrap_gold_baseline'}))

    # gold_freeze_snapshot.write_gold_bundle requires seq to be positive.
    # Bootstrap GOLD is a special case: we create a deterministic baseline
    # without depending on any previous runs.
    bootstrap_seq = 1
    res = write_gold_bundle(
        work_root=work_root,
        seq=bootstrap_seq,
        contract_id='bootstrap',
        repo_root=repo_root,
        touched_files=touched_files,
        contract=contract,
        contract_hash=contract_hash,
        work_item_hash=work_item_hash,
    )

    write_gold_latest(
        work_root=work_root,
        seq=bootstrap_seq,
        contract_id='bootstrap',
        bundle_relpath=res.bundle_relpath,
        bundle_hash=res.bundle_hash,
        prev_hash=res.prev_hash,
    )

    return read_gold_latest(work_root)
