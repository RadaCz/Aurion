import os
import tempfile


def _write_exports_manifest(workdir: str, content: bytes) -> None:
    p = os.path.join(workdir, "exports")
    os.makedirs(p, exist_ok=True)
    with open(os.path.join(p, "manifest.json"), "wb") as f:
        f.write(content)


def _read_bytes(path: str) -> bytes:
    with open(path, "rb") as f:
        return f.read()


def test_reproduce_latest_deliverable_is_deterministic_across_workroots() -> None:
    """Two independent work_roots with same exports/manifest.json + same seed must yield identical outputs."""

    from studio.order_lifecycle import reproduce_latest_deliverable

    content = b'{"schema":"exports_manifest_v1","items":[{"path":"demo.txt","sha256":"00"}]}'

    with tempfile.TemporaryDirectory() as w1, tempfile.TemporaryDirectory() as w2:
        _write_exports_manifest(w1, content)
        _write_exports_manifest(w2, content)

        r1 = reproduce_latest_deliverable(workdir=w1, order_id="ORD1", seed=7)
        r2 = reproduce_latest_deliverable(workdir=w2, order_id="ORD1", seed=7)
        assert r1.get("ok") is True
        assert r2.get("ok") is True

        m1 = os.path.join(w1, "studio", "out", "demo", "manifest.json")
        m2 = os.path.join(w2, "studio", "out", "demo", "manifest.json")
        c1 = os.path.join(w1, "studio", "out", "demo", "receipt.json")
        c2 = os.path.join(w2, "studio", "out", "demo", "receipt.json")

        assert _read_bytes(m1) == _read_bytes(m2)
        assert _read_bytes(c1) == _read_bytes(c2)
