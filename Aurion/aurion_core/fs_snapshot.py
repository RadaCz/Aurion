
import shutil, os
from .errors import SnapshotError

SNAP = ".freeze"

def freeze(workdir):
    dst = os.path.join(workdir, SNAP)
    if os.path.exists(dst):
        shutil.rmtree(dst)
    # Copy file bytes only (avoid carrying filesystem metadata like mtimes)
    # to reduce nondeterministic differences between machines/filesystems.
    shutil.copytree(
        workdir,
        dst,
        ignore=shutil.ignore_patterns(SNAP),
        copy_function=shutil.copyfile,
    )

def rollback(workdir):
    src = os.path.join(workdir, SNAP)
    if not os.path.exists(src):
        raise SnapshotError("No snapshot to rollback")
    # Deterministic traversal order (helps reproducibility and debugging).
    for name in sorted(os.listdir(workdir)):
        if name == SNAP:
            continue
        p = os.path.join(workdir, name)
        if os.path.isdir(p):
            shutil.rmtree(p)
        else:
            os.remove(p)
    shutil.copytree(src, workdir, dirs_exist_ok=True, copy_function=shutil.copyfile)
