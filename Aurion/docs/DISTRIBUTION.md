# Distribution note

This tree may ship as a **zip snapshot** without a valid `.git/` directory.

## If you received a snapshot

- Run from `Aurion/` folder.
- Use **`AURION.cmd play`** — not raw `serve_and_smoke` unless debugging.
- Runtime workdirs: prefer `../_aurion_work_root/` (outside repo).
- Do not commit `__pycache__`, `.pytest_cache`, `_pid.txt` — see `.gitignore`.

## If this is a git working copy

```powershell
git init   # only if starting fresh
# .gitignore is included
```

## Single version identifier

`VERSION.txt` at repo root. Tests read it dynamically — do not hardcode v666 in new docs.
