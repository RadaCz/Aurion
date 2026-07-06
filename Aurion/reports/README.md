# Reports directory

Three meanings were mixed here; split over time:

| Subfolder | Purpose |
|-----------|---------|
| `latest/` | Last regeneratable gate JSON/MD (copy or symlink from tools) |
| `releases/` | Frozen release evidence (do not overwrite) |
| `playtests/` | Human playtest notes, triage, backlog |

**Runtime / scratch** belongs in `../_aurion_work_root/`, not committed.

**Never package in audit ZIPs or treat as canon:**

- `reports/_gate_tmp*/`
- `reports/**/game_work/`
- pytest logs at repo root (evidence only)

If you see these in a ZIP, they are stale runtime artifacts — ignore for product decisions.

## Historical (root-level files)

Many `*_V666.md`, gate outputs, and pytest logs at repo root are **evidence**, not current status.
See `docs/STATUS.md` and `docs/product/CURRENT_SCOPE.md` for what is live today.
