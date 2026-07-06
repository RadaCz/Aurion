from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any, Dict, List

from .canonical_json import canonical_dumps


@dataclass(frozen=True)
class Verdict:
    run_id: str
    contract_id: str
    result: str
    reason: str
    failed_checks: List[str]
    passed_checks: List[str]
    artifacts: List[str]
    timestamp: int

    def to_dict(self) -> Dict[str, Any]:
        return {
            "run_id": self.run_id,
            "contract_id": self.contract_id,
            "result": self.result,
            "reason": self.reason,
            "failed_checks": list(self.failed_checks),
            "passed_checks": list(self.passed_checks),
            "artifacts": list(self.artifacts),
            "timestamp": self.timestamp,
        }


def generate_verdict(
    *,
    contract_id: str,
    result: str,
    reason: str,
    failed_checks: List[str],
    passed_checks: List[str],
    artifacts: List[str],
    timestamp: int,
) -> Verdict:
    base = {
        "contract_id": str(contract_id),
        "result": str(result),
        "reason": str(reason),
        "failed_checks": list(failed_checks),
        "passed_checks": list(passed_checks),
        "artifacts": list(artifacts),
        "timestamp": int(timestamp),
    }
    run_id = str(uuid.uuid5(uuid.NAMESPACE_URL, canonical_dumps(base)))
    return Verdict(run_id=run_id, **base)
