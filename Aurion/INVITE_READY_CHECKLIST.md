# Aurion – Invite-ready checklist (Alpha/Beta)

_Last updated: 2026-07-10 (v708)._ This is the minimal, binary gate to safely invite external testers.

## 0) Preconditions
- Use a **fresh work root** for the invite build (do not reuse a dev workdir).
- Do not change locked/ops files after manifest is frozen.

## 1) Tests (must be green)

```cmd
AURION.cmd verify          # dev lane (~4 min)
AURION.cmd rc              # release candidate gate (~5 min)
```

Expected: `... passed` and **no FAIL**.

## 2) Freeze manifest (must verify)

```cmd
python scripts/freeze_manifest.py --verify
```

Expected: `[OK] Manifest verification PASS`

## 3) Loop proof on the real stack (must PASS)

```cmd
python -m tools.play_html_golden_loop_gate_v1
```

Expected: `PLAY_HTML_GOLDEN_LOOP_PASS`

## 4) Public-surface security gate (before sharing any URL)

```cmd
python -m tools.public_surface_exposure_gate_v1 --base <url>
```

Expected: exit code 0 (destructive/dev endpoints gated).

## 5) Tester materials

- Brief: [FRIEND_TESTER_GUIDE.md](FRIEND_TESTER_GUIDE.md)
- Protocol: `reports/playtests/HUMAN_PLAYTEST_15MIN_V669.md`
- Ops: `docs/ops/LIVE_BETA_OPS.md`

## When to invite testers

Invite testers only when steps **1–4** are all green.
