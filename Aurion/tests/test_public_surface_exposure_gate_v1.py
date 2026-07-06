"""The public-surface exposure gate passes against a properly-hardened Game API.

Hardened posture for hosted-alpha: AURION_PUBLIC_MODE=1, AURION_DEV_MODE off, and BOTH an
admin token and an ops API key configured. In that posture every debug/admin/destructive/
ops route must answer with a guard status (401/403/404/503) while public routes stay
reachable. This locks in the "no-debug exposure" contract and the reset_world fix together,
and documents that the hardened posture requires *both* secrets set (otherwise ops routes,
which are open when no key is configured, would be publicly readable).
"""

from pathlib import Path

from game.mvp.tick_runner import init_workdir
from tests._helpers.game_api_server import start_game_api_server
from tools.public_surface_exposure_gate_v1 import run_gate


def test_exposure_gate_passes_on_hardened_game_api(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("AURION_PUBLIC_MODE", "1")
    monkeypatch.setenv("AURION_ADMIN_TOKEN", "test_admin_token_xyz")
    monkeypatch.setenv("AURION_OPS_API_KEY", "test_ops_key_abc")
    monkeypatch.delenv("AURION_DEV_MODE", raising=False)

    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=1000)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        doc = run_gate(
            base=f"http://127.0.0.1:{port}",
            game_api_only=True,
            report_path=tmp_path / "exposure_report.json",
        )

    assert doc["ok"] is True, f"exposure gate failed: {doc['failed_checks']}"
    assert doc["verdict"] == "AURION_NO_DEBUG_EXPOSURE_PASS"
    # The destructive reset route must be among the verified-blocked checks.
    reset = next(c for c in doc["checks"] if "reset_world" in c["name"])
    assert reset["ok"] is True and "private_blocked" in reset["name"]
