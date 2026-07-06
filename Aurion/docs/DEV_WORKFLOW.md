# Dev workflow

## One-command local gate

Run the quick CI gate:

```bash
python scripts/ci_quick.py
```

Run the same gate with xdist (when pytest-xdist is installed):

```bash
python scripts/ci_quick.py --xdist
```

Control worker count and per-step timeouts:

```bash
python scripts/ci_quick.py --xdist --xdist-workers 2
python scripts/ci_quick.py --timeout-seconds 900
```

## Pre-commit

Install dev tools:

```bash
python -m pip install -r requirements-dev.txt
```

Install hooks:

```bash
python -m pre_commit install
```

Hooks run:

- ruff lint + format check
- `python scripts/ci_quick.py --skip-botlane`

## CI

GitHub Actions runs `python scripts/ci_quick.py` on each push and PR.
