from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Dict, List

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write


def _sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def _latest_version_id(repo_root: Path) -> str:
    markers = sorted(repo_root.glob('AURION_VERSION_V*.txt'), key=lambda p: p.name)
    latest = 0
    for p in markers:
        name = p.name
        raw = name.replace('AURION_VERSION_V', '').replace('.txt', '')
        if raw.isdigit():
            latest = max(latest, int(raw))
    return f"v{latest}" if latest > 0 else "v0"


def build_rc_manifest_v1(*, repo_root: Path, dist_dir: Path) -> Dict[str, Any]:
    """Build deterministic manifest for dist directory."""
    version_id = _latest_version_id(repo_root)

    files: List[Dict[str, Any]] = []
    total_size = 0
    for fp in sorted(dist_dir.rglob('*'), key=lambda p: p.as_posix()):
        if not fp.is_file():
            continue
        rel = fp.relative_to(dist_dir).as_posix()
        size = int(fp.stat().st_size)
        total_size += size
        files.append({
            'path': rel,
            'sha256': _sha256_file(fp),
            'size_bytes': size,
        })

    cfg_defaults = {
        'AURION_MODE': 'open_beta',
        'AURION_WEB_ROOT': 'clients/game_api/web_ui',
        'AURION_WORKDIR': '_aurion_work_root',
    }

    payload: Dict[str, Any] = {
        'schema': 'rc_manifest_v1',
        'ok': True,
        'version_id': version_id,
        'files': files,
        'total_size_bytes': int(total_size),
        'config_defaults': cfg_defaults,
    }
    return payload


def write_rc_manifest_v1(*, repo_root: Path, dist_dir: Path, out_path: Path) -> Path:
    # rc manifests are artifacts; dist/ is allowed for release tooling.
    guard_repo_write(out_path, extra_allowed_toplevel=("dist",))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc = build_rc_manifest_v1(repo_root=repo_root, dist_dir=dist_dir)
    out_path.write_text(canonical_dumps(doc) + '\n', encoding='utf-8')
    return out_path


def main() -> int:
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument('--dist-dir', required=True)
    p.add_argument('--out', required=True)
    args = p.parse_args()

    repo_root = Path(__file__).resolve().parents[2]
    dist_dir = Path(str(args.dist_dir))
    out_path = Path(str(args.out))
    write_rc_manifest_v1(repo_root=repo_root, dist_dir=dist_dir, out_path=out_path)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
