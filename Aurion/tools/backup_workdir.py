from __future__ import annotations

import argparse
import time
from pathlib import Path

from aurion_core.path_policy import guard_repo_write

FILES = [
    "world.json",
    "world_meta.json",
    "players.json",
    "villages.json",
    "market.json",
    "alliances.json",
    "npc_state.json",
    "leaderboard.json",
]


def snapshot_workdir(workdir: str, *, out_root: str, keep: int = 10) -> Path:
    wd = Path(workdir)
    if not wd.exists():
        raise SystemExit(f"workdir not found: {wd}")

    root = guard_repo_write(Path(out_root))
    root.mkdir(parents=True, exist_ok=True)

    ts = time.strftime("%Y%m%d_%H%M%S")
    snap_dir = root / f"snapshot_{ts}"
    snap_dir.mkdir(parents=True, exist_ok=False)

    copied: list[str] = []
    for name in FILES:
        src = wd / name
        if not src.exists():
            continue
        dst = snap_dir / name
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(src.read_bytes())
        copied.append(name)

    meta_lines = [f"workdir={wd}", f"time={ts}"] + [f"file={x}" for x in copied]
    (snap_dir / "_meta.txt").write_text("\n".join(meta_lines) + "\n", encoding="utf-8")

    # Rotation: keep newest N snapshots.
    keep_n = max(1, int(keep))
    snaps = sorted([p for p in root.iterdir() if p.is_dir() and p.name.startswith("snapshot_")])
    if len(snaps) > keep_n:
        for old in snaps[:-keep_n]:
            for child in sorted(old.rglob("*"), reverse=True):
                try:
                    if child.is_file() or child.is_symlink():
                        child.unlink(missing_ok=True)  # type: ignore[arg-type]
                    elif child.is_dir():
                        child.rmdir()
                except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                    print('[OPS_WARN] tools swallowed exception', str(e))
                    pass
            try:
                old.rmdir()
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                print('[OPS_WARN] tools swallowed exception', str(e))
                pass

    return snap_dir


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--out", default="backups")
    ap.add_argument("--keep", type=int, default=10)
    args = ap.parse_args()

    d = snapshot_workdir(args.workdir, out_root=args.out, keep=args.keep)
    print(str(d))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
