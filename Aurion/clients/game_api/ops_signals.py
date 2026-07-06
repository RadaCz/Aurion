"""Ops signals for operational warnings.

Minimal module for emitting operational warnings without dependencies on core.
"""

from __future__ import annotations

import sys


def ops_warn(code: str, detail: str) -> None:
    """Emit an operational warning to stderr.
    
    Args:
        code: Machine-readable warning code
        detail: Human-readable detail message
        
    Format: [OPS_WARN] <code> <detail>
    """
    print(f"[OPS_WARN] {code} {detail}", file=sys.stderr)
