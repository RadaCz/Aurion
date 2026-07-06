from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any, Dict

from aurion_core.canonical_json import canonical_dumps


def _read_json(p: Path) -> Any:
    import json

    try:
        return json.loads(p.read_text(encoding='utf-8'))
    except (OSError, ValueError, TypeError, UnicodeDecodeError):
        return {}


def _write_text(p: Path, txt: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(txt, encoding='utf-8')


def freeze_world(*, workdir: str, reason: str) -> Dict[str, Any]:
    wd = Path(workdir)
    world_path = wd / 'world.json'
    world = _read_json(world_path)
    tick = int(world.get('tick') or 0) if isinstance(world, dict) else 0

    ops = wd / 'ops'
    ops.mkdir(parents=True, exist_ok=True)

    reason_doc = {
        'schema': 'freeze_reason_v1',
        'tick': int(tick),
        'reason': str(reason),
        'ok': True,
    }
    (ops / 'freeze_reason.json').write_text(canonical_dumps(reason_doc) + '\n', encoding='utf-8')
    _write_text(ops / 'freeze_tick.txt', str(int(tick)) + '\n')

    if isinstance(world, dict):
        world['frozen'] = True
        world['freeze_reason'] = str(reason)
        world['freeze_tick'] = int(tick)
        world['season_status'] = str(world.get('season_status') or 'ENDED')
        import json
        world_path.write_text(json.dumps(world, ensure_ascii=False, sort_keys=True) + '\n', encoding='utf-8')

    return reason_doc


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--workdir', required=True)
    ap.add_argument('--mode', choices=['warn', 'freeze', 'export'], default='warn')
    ap.add_argument('--reason', default='guardian_freeze')
    args = ap.parse_args()

    if args.mode == 'freeze':
        freeze_world(workdir=str(args.workdir), reason=str(args.reason))
        return 0
    # warn/export are no-ops for now (tools exist elsewhere); keep deterministic.
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
