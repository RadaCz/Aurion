---
name: aurion-slice-commit
description: Safely stage and commit one vertical slice in AURION's shared dirty worktree (git root Aurion/, local-only, owner hunks mixed in). Use whenever committing anything in this repo, or when the user says "commit", "commitni", "ulož to do gitu".
---

# AURION slice commit

The worktree is shared state: the owner and multiple agent sessions keep uncommitted work in it, and **there is no remote — nothing here is recoverable if destroyed**. This skill produces one clean vertical-slice commit containing exactly your change, with proof that nothing foreign was swept in.

## Hard rules

- Work from inside `Aurion\` (the git root), not the v36 root.
- **Forbidden always:** `git add -A`, `git add .`, `git add -u`, `git commit -a`, `git stash`, `git clean`, `git checkout -- <file you didn't change>`, `git reset --hard`, any `--force`, any history rewrite (`rebase`, `commit --amend` on pushed... amend at all — prefer a follow-up commit).
- One commit = one vertical slice: implementation + its tests + its doc updates. Two unrelated fixes = two commits.
- Message format: `type(scope): lowercase imperative` — types seen in history: `fix`, `test`, `docs`, `game`, `studio`, `chore`. Example: `fix(dungeon): validate squad before consuming key`.

## Procedure

### 1. Inventory what changed

```powershell
git status --porcelain
git diff --stat
```

Partition every changed/untracked path into three buckets:
- **MINE** — files this session created or edited.
- **SHARED** — files this session edited that *also* contain someone else's uncommitted hunks (check with `git diff <file>` — hunks you don't recognize are not yours).
- **FOREIGN** — everything else: owner stash dirs (`.c*_owner_stash/`, `.tmp_*`), `.bak` files, `reports/*` you didn't generate, other agents' modules. Untouchable.

Red flag: if `git diff <file>` shows the whole file rewritten (CRLF churn from a Windows `write_text`), fix the line endings back to LF before staging — don't commit a whole-file rewrite for a 3-line change.

### 2. Stage MINE files by explicit path

```powershell
git add Aurion-relative/path/one.py tests/test_thing_v1.py docs/DEV_MAP.md
```

Never wildcards across directories. Tab-complete or paste exact paths.

### 3. Stage SHARED files by filtered hunks

For a file like `tick_runner.py` or `service.py` that carries owner hunks alongside yours:

```powershell
# Export the full diff of that file
git diff -- game/mvp/tick_runner.py > ..\..\_slice.patch
```

Edit `_slice.patch` down to only your hunks (delete foreign hunk blocks entirely, keep the file header), then:

```powershell
git apply --cached ..\..\_slice.patch
# verify: staged vs unstaged split is what you intended
git diff --cached --stat
git diff --stat
```

If `git apply --cached` rejects the patch, the hunk context overlaps a foreign hunk — re-cut the patch with more context (`git diff -U10`) rather than staging the whole file.

### 4. Pre-commit verification

- `git diff --cached --stat` — every listed path is MINE or an approved SHARED hunk. Any surprise path → `git restore --staged <path>` (this only unstages; it never touches the worktree).
- If test files were added/renamed: `python -m tools.tests_manifest`, then stage the regenerated `tests/TEST_MANIFEST.json` **only if its diff contains just your tests** — if it embeds other dirty tests, revert the regen and note it in the worklog (precedent: commit `5da1b38`).
- Run the relevant test lane (see `aurion-verify` skill) *before* committing, not after.

### 5. Commit and record

```powershell
git commit -m "fix(scope): what it does"
```

(`git add`/`git commit` can be slow on this machine — minutes; run long ones in background and watch for a stale `.git/index.lock` if a previous command was interrupted. Remove the lock only after confirming no git process is running.)

Then append to `Aurion/.agents/fable/WORKLOG.md`:
- commit hash + subject
- verification run (which lane/gates, result)
- **staging proof** — one line stating which foreign hunks in shared files were excluded (e.g. "service.py: 4 worktree hunks → 1 staged; owner mafia/questline hunks untouched").

## When to stop and ask instead

- You cannot cleanly separate your hunks from foreign ones in a shared file.
- The slice would need to delete a test, golden baseline, or gate.
- `.agents/fable/STATE.md` says "Do not commit yet" for the workstream you're in — that constraint wins until the owner lifts it.
