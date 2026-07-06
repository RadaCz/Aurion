import os
from pathlib import Path


def test_dev_balance_override_path_is_outside_repo(tmp_path):
    repo_root = Path(__file__).resolve().parents[1]
    os.environ["AURION_DATA_DIR"] = str(tmp_path)

    from clients.game_api import service as svc

    p = svc._balance_override_path(require_env=True)
    assert str(p).startswith(str(tmp_path))

    # Must not be under repo root
    try:
        p.resolve().relative_to(repo_root.resolve())
        assert False, "balance override path must not be inside repo"
    except ValueError:
        # ValueError is raised when path is not relative to repo_root - this is expected
        pass
