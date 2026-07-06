# AURION_ROADMAP (canonical)

Goal: download ZIP -> set tokens -> run one command -> play -> share.

This file is shipped in every ZIP.

---

## Proof baseline
- Windows proof: V43 pytest passed 256/256 in 156.75s.

---

## Next step

1) Test gates: organism shards
- Use `VERIFY_PR_GATE.cmd` for fast check.
- Use `VERIFY_NIGHTLY.cmd` for integration/e2e/regression.
- Static gate is wired: `VERIFY_STATIC.cmd` runs in PR gate.
- Packaging/boot gate is wired: `VERIFY_PACKAGING.cmd` runs in PR and Release gates.

2) Open Beta: single start command
- `RUN_OPEN_BETA.cmd` is the only required command.
- `RUN_OPEN_BETA.cmd` calls `ENV_CHECK.cmd open_beta` (preflight)

### Immediate
- Use `POWERSHELL_QUICKSTART.md` for correct verify invocation in PowerShell (`.\VERIFY_*.cmd`).
- DONE: `ENV_CHECK.cmd` exists (dev/open_beta modes) and is used by `RUN_OPEN_BETA.cmd`.
- DONE: `VERIFY_BOOT.cmd` exists (boot sanity = runs `SMOKE_ALL.cmd`).
- Next: add a headless beta-stack health gate that starts services without spawning multiple windows and checks `/api/health`.
