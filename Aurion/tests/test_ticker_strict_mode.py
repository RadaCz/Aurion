import json
import os
import subprocess
import sys
from pathlib import Path


def test_ticker_strict_fails_on_corrupted_commands(tmp_path: Path):
    """Strict ticker must fail (not sanitize) on corrupted commands.jsonl."""
    workdir = tmp_path / "wd"
    workdir.mkdir()

    # Init baseline world deterministically.
    r = subprocess.run(
        [sys.executable, "tools/game_tick_runner.py", str(workdir), "--init", "--seed", "1", "--ticks", "0"],
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stdout + "\n" + r.stderr

    # Bump world tick to 1 so sanitize would normally drop stale lines.
    world_path = workdir / "world.json"
    world = json.loads(world_path.read_text(encoding="utf-8"))
    world["tick"] = 1
    world_path.write_text(json.dumps(world, indent=2, sort_keys=True), encoding="utf-8")

    # Create a corrupted commands.jsonl (invalid JSON line).
    (workdir / "commands.jsonl").write_text("{not json}\n", encoding="utf-8")

    env = os.environ.copy()
    env["AURION_TICKER_STRICT"] = "1"

    r2 = subprocess.run(
        [sys.executable, "-m", "clients.ticker.ticker_service", str(workdir), "--once"],
        env=env,
        capture_output=True,
        text=True,
    )
    assert r2.returncode != 0, "Strict ticker must fail on corrupted commands.jsonl"
