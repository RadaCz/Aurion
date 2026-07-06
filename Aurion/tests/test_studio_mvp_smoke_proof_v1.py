from __future__ import annotations

import json
import tempfile
from pathlib import Path


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_studio_mvp_smoke_proof_bootstraps_deliverable_and_verifies() -> None:
    from tools.studio_mvp_smoke_proof import export_studio_mvp_smoke_proof
    from tools.studio_trust_gate_proof import verify_studio_trust_gate_v2

    repo_root = Path(__file__).resolve().parents[1]

    with tempfile.TemporaryDirectory() as d:
        work_root = Path(d)
        (work_root / ".aurion" / "status").mkdir(parents=True, exist_ok=True)

        out = export_studio_mvp_smoke_proof(repo_root=repo_root, work_root=work_root, seed=1)
        assert out.exists() and out.is_file()

        rep = _read_json(out)
        assert rep.get("schema") == "studio_mvp_smoke_v1"
        assert rep.get("ok") is True

        deliver_dir = work_root / "studio" / "out" / "demo"
        assert (deliver_dir / "manifest.json").is_file()
        assert (deliver_dir / "receipt.json").is_file()

        v = verify_studio_trust_gate_v2(work_root=work_root)
        assert isinstance(v, dict)
        assert v.get("ok") is True