# Version files

## Canonical (repo root)

| File | Purpose |
|------|---------|
| `VERSION.txt` | Single-line build id — gates, portal, tests pin this |
| `AURION_VERSION_V704.txt` | Current release snapshot (human + machine readable) |

## Archive

| Location | Purpose |
|----------|---------|
| `versions/archive/AURION_VERSION_V*.txt` | Historical release snapshots |
| `docs/build_notes_archive/` | Legacy build notes |

When a new release is cut:

1. Bump `VERSION.txt`
2. Add `AURION_VERSION_V<NNN>.txt` at root
3. Move the previous root snapshot to `versions/archive/`

Do not delete archived versions — tests and evidence packs may reference them.
