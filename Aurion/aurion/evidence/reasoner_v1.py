from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

def _canon(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

def _sha256_hex(b: bytes) -> str:
    h = hashlib.sha256()
    h.update(b)
    return h.hexdigest()

@dataclass(frozen=True)
class EvidencePack:
    pack: Dict[str, Any]
    pack_hash: str

def build_evidence_pack_v1(*, verdict: str, baseline_hash: Optional[str], baseline_diff_hash: Optional[str],
                         test_results: Optional[List[Dict[str, Any]]],
                         policy_errors: Optional[Sequence[str]], gate_errors: Optional[Sequence[str]]) -> EvidencePack:
    """Deterministic evidence pack (informational)."""
    v = str(verdict).strip().upper()
    failing: List[str] = []
    refs: List[str] = []
    if isinstance(test_results, list):
        for tr in test_results:
            if not isinstance(tr, dict):
                continue
            fs = tr.get('failures')
            if isinstance(fs, list):
                for fval in fs:
                    if isinstance(fval, str):
                        failing.append(fval)
            frs = tr.get('file_refs')
            if isinstance(frs, list):
                for rval in frs:
                    if isinstance(rval, str):
                        refs.append(rval)
    failing_s = sorted(set([x for x in failing if x]))
    refs_s = sorted(set([x for x in refs if x]))
    pack: Dict[str, Any] = {
        'verdict': v,
        'baseline_hash': baseline_hash,
        'baseline_diff_hash': baseline_diff_hash,
        'failing_tests': failing_s,
        'file_refs': refs_s,
        'policy_errors': sorted(set([str(x) for x in (policy_errors or [])])) ,
        'gate_errors': sorted(set([str(x) for x in (gate_errors or [])])) ,
    }
    h = _sha256_hex(_canon(pack))
    return EvidencePack(pack=pack, pack_hash=h)
