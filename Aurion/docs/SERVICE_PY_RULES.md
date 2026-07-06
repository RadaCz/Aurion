# Service.py Protection Rules (Wave 4)

**Hard rules for editing `clients/game_api/service.py` - protected monolith.**

## 10 Hard Rules

### 1. No Automatic Indent Fixers
- **NEVER** use automatic indent fixers on service.py
- **NEVER** reformat entire blocks without explicit context
- Indent changes must be intentional and minimal

### 2. No Try/Except Block Edits Without Context
- **REQUIRED**: Show ±40 lines of context before editing any try/except block
- **REQUIRED**: Verify try/except structure integrity after edit
- **FORBIDDEN**: Adding new try/except blocks (except micro-hooks)

### 3. Compile Check After Every Change
- **MANDATORY**: Run `python -m py_compile clients/game_api/service.py` after EVERY edit
- **MANDATORY**: Run `pytest -q --collect-only` after EVERY edit
- **STOP PROTOCOL**: If either fails → immediately revert last change

### 4. Gate Check Before Committing
- **MANDATORY**: Run `python scripts/beta_readiness_gate.py` before any commit
- **STOP PROTOCOL**: If gate fails → fix issues before proceeding

### 5. Only Allowed Change Types

#### ✅ ALLOWED:
- Import statements at top (adding new imports)
- 1-2 line micro-hooks (calling helper functions)
- Payload enrichment (adding fields to existing dicts)

#### ❌ FORBIDDEN:
- New try/except blocks
- New nested control structures
- Large refactoring
- Automatic formatting
- Moving code blocks

### 6. Micro-Hook Pattern Only
When adding functionality:
1. Create new small module (e.g., `ops_signals.py`, `refusal_explain.py`)
2. Add import at top of service.py
3. Call helper function in existing return/response (1-2 lines max)

### 7. No Broad Exception Handlers
- **FORBIDDEN**: `except Exception:`
- **FORBIDDEN**: Bare `except:`
- **REQUIRED**: Specific exception types or explicit failure with exit

### 8. Structure Integrity
- Every `except` must have matching `try` at same indent level
- Multiple `except` blocks per `try` are allowed
- Use `python scripts/service_py_guard.py` to verify structure

### 9. Revert Protocol
When gate/compile fails:
1. **STOP** immediately
2. Revert last change (git or manual)
3. Re-run checks
4. Only proceed when all checks pass

### 10. Documentation
- Document any exception to these rules
- Add comments explaining why specific patterns are used
- Update this document if rules need adjustment

## Enforcement

- `scripts/beta_readiness_gate.py` - Automated checks
- `scripts/service_py_guard.py` - Structure audit
- `scripts/freeze_manifest.py` - GOLD_0 checkpoint

## Examples

### ✅ GOOD: Micro-hook import
```python
from clients.game_api.ops_signals import ops_warn
```

### ✅ GOOD: Micro-hook call
```python
payload["reason_code"] = error_code
payload["reason_text"] = explain_refusal(error_code)
```

### ❌ BAD: New try/except
```python
try:
    new_logic()
except Exception:
    pass
```

### ❌ BAD: Large refactoring
```python
# Moving 50+ lines of code
```

## Check Commands

```bash
# After every edit:
python -m py_compile clients/game_api/service.py
pytest -q --collect-only

# Before commit:
python scripts/beta_readiness_gate.py
python scripts/service_py_guard.py
```

## Audit Log

| Date | Baseline | Lines added | Reason |
|------|----------|-------------|--------|
| 2026-06-10 | 14215 → 14279 | +64 | Patches 618+624: last_action_report endpoint + write block after POST /api/game/command (player_id whitelist regex, filename helper, GET handler, write-after-command with explicit error surfacing) |


## AURION-602 audit note

`clients/game_api/service.py` baseline was raised from 14279 to 14473 lines after the 601 consolidation fix because the service surface now carries explicit player-facing Last Action Report and cockpit compatibility adapters. This is accepted as a consolidation debt item, not permission for uncontrolled future growth. The size contract remains active with the standard grace window.

## v657 ratchet-down note (2026-06-24)

`clients/game_api/service.py` baseline was RATCHETED DOWN from 14473 to 14302 lines after extracting the
quick/* POST routes (`/api/game/quick/{build,train,scout,raid,attack_npc,expedition}`) into
`clients/game_api/quick_actions_route.py` (`handle_quick_post`, a verbatim move: only `self.` -> `handler.`
plus explicit imports). HTTP status codes, error paths, the last_action_report behavior, and the autotick
ergonomics are unchanged (guarded by test_play_html_command_contracts_v1, test_play_html_golden_loop_v1/v2,
test_combat_loop_depth_v1, test_quick_raid_troops_v1, test_last_action_report_helper_v1,
test_quick_actions_route_contract_v1). Rule going forward: **extract, don't inline** — do not raise the
baseline back; add new POST routes as their own route modules.
