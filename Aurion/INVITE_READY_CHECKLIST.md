# Aurion – Invite-ready checklist (Alpha/Beta)

This is the minimal, binary gate to safely invite external testers.

## 0) Preconditions
- Use a **fresh work root** for the invite build (do not reuse a dev workdir).
- Do not change locked/ops files after manifest is frozen.

## 1) Full tests (must be green)
Run on Windows:

```cmd
AURION_PYTEST_FULLRUN.cmd
```

Expected: `... passed, ... skipped` and **no FAIL**.

## 2) Freeze manifest (must verify)

```cmd
python scripts/freeze_manifest.py --verify
```

Expected: `[OK] Manifest verification PASS`

## 3) Ship gate (must say ship_required_objectives_ok=true)

```cmd
python -m tools.scoreboard_verify --mode ship --work-root ..\_aurion_work_root
```

Expected: JSON contains:
- `"ship_required_objectives_ok": true`

## 4) Beta stack health gate (must be OK)
Local host check:

```cmd
VERIFY_BETA_HEALTH.cmd
```

Public host check (bind services to 0.0.0.0):

```cmd
VERIFY_PUBLIC_BETA_HEALTH.cmd
```

Expected: exit code 0 and health endpoints return 200.

## 5) RC bundle (optional but recommended)

```cmd
python -m tools.release.build_rc_bundle --rc RC0 --dist-dir dist
```

Outputs: `dist/Aurion_RC0.zip` + `dist/rc_manifest.json`

## When to invite testers
Invite testers only when steps **1–4** are all green.
