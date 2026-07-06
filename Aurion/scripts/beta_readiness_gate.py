"""Beta Readiness Gate (PART 4).

Deterministic checks to verify "ready for reality":
- Studio bundle verify self-check PASS
- Test runner with explicit verdict
- No silent swallow in service.py
- Explain registry exists

Returns: VERDICT: PASS/FAIL with exit code.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def check_studio_bundle_verify() -> tuple[bool, str]:
    """PART 4A: Run studio.bundle_verify self-check."""
    try:
        result = subprocess.run(
            [sys.executable, "-m", "studio.test_bundle_verify_self_check"],
            capture_output=True,
            text=True,
            timeout=120,
        )
        if result.returncode == 0:
            return True, "studio bundle verify self-check PASS"
        else:
            return False, f"studio bundle verify self-check FAIL: {result.stderr[:200]}"
    except subprocess.TimeoutExpired:
        return False, "studio bundle verify self-check TIMEOUT"
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as e:
        return False, f"studio bundle verify self-check EXCEPTION: {type(e).__name__}: {e}"


def check_test_runner_verdict() -> tuple[bool, str]:
    """PART 4A: Verify test runner prints VERDICT."""
    try:
        result = subprocess.run(
            [sys.executable, "scripts/run_tests_with_verdict.py", "--version"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        output = result.stdout + result.stderr
        if "VERDICT:" in output:
            return True, "test runner prints VERDICT"
        else:
            return False, "test runner does not print VERDICT"
    except subprocess.TimeoutExpired:
        return False, "test runner check TIMEOUT"
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as e:
        return False, f"test runner check EXCEPTION: {type(e).__name__}: {e}"


def check_no_service_structure_corruption() -> tuple[bool, str]:
    """LAYER 2B: Check service.py try/except structure integrity."""
    repo_root = Path(__file__).resolve().parents[1]
    service_py = repo_root / "clients" / "game_api" / "service.py"
    
    if not service_py.exists():
        return False, "service.py not found"
    
    try:
        content = service_py.read_text(encoding="utf-8")
        lines = content.splitlines()
        
        # Track try/except stack by indent level
        # Each try can have multiple except blocks, so we track active try blocks
        try_stack = []  # List of (indent_level, line_num, except_count)
        
        for i, line in enumerate(lines, 1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            
            # Calculate indent level (spaces before first non-space)
            indent = len(line) - len(line.lstrip())
            
            if stripped.startswith("try:"):
                try_stack.append((indent, i, 0))  # (indent, line, except_count)
            elif stripped.startswith("except"):
                # Find matching try at same indent level
                found_match = False
                for j in range(len(try_stack) - 1, -1, -1):
                    try_indent, try_line, except_count = try_stack[j]
                    if try_indent == indent:
                        found_match = True
                        # Increment except count for this try
                        try_stack[j] = (try_indent, try_line, except_count + 1)
                        break
                
                if not found_match:
                    return False, f"service_try_except_corrupt:line={i}"
            elif stripped.startswith("finally:"):
                # Finally closes the try block
                found_match = False
                for j in range(len(try_stack) - 1, -1, -1):
                    try_indent, try_line, except_count = try_stack[j]
                    if try_indent == indent:
                        found_match = True
                        # Remove matched try and all nested ones
                        try_stack = try_stack[:j]
                        break
                
                if not found_match:
                    return False, f"service_try_except_corrupt:line={i}"
        
        return True, "service.py structure OK"
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as e:
        return False, f"check_no_service_structure_corruption EXCEPTION: {type(e).__name__}: {e}"


def check_no_broad_except() -> tuple[bool, str]:
    """PART 4A: Check for forbidden 'except Exception:' in service.py."""
    repo_root = Path(__file__).resolve().parents[1]
    service_py = repo_root / "clients" / "game_api" / "service.py"
    
    if not service_py.exists():
        return False, "service.py not found"
    
    try:
        content = service_py.read_text(encoding="utf-8")
        lines = content.splitlines()
        
        for i, line in enumerate(lines, 1):
            stripped = line.strip()
            # Check for bare 'except Exception:' (not in comments)
            if stripped.startswith("except Exception:") and not stripped.startswith("#"):
                return False, f"service.py line {i}: bare 'except Exception:' found"
            # Check for 'except:' (bare except)
            if stripped == "except:" and i > 0 and not lines[i-2].strip().startswith("#"):
                return False, f"service.py line {i}: bare 'except:' found"
        
        return True, "no forbidden broad-except patterns"
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as e:
        return False, f"check_no_broad_except EXCEPTION: {type(e).__name__}: {e}"


def check_no_broad_except_in_critical_paths() -> tuple[bool, str]:
    """LAYER 2C: Forbid broad-except in critical files."""
    repo_root = Path(__file__).resolve().parents[1]
    critical_files = [
        "clients/game_api/service.py",
        "studio/bundle_verify.py",
        "studio/bundle_verify_cli.py",
        "scripts/beta_readiness_gate.py",
    ]
    
    for rel_path in critical_files:
        file_path = repo_root / rel_path
        if not file_path.exists():
            continue  # Skip if file doesn't exist
        
        try:
            content = file_path.read_text(encoding="utf-8")
            lines = content.splitlines()
            
            for i, line in enumerate(lines, 1):
                stripped = line.strip()
                if not stripped or stripped.startswith("#"):
                    continue
                
                # Check for 'except Exception:' (not in comments)
                if stripped.startswith("except Exception:"):
                    # Allow if it's in a tooling script and explicitly fails
                    if "scripts/" in rel_path or "studio/" in rel_path:
                        # Check if it's followed by exit/fail
                        lookahead = "\n".join(lines[i:i+5])
                        if "exit" in lookahead.lower() or "fail" in lookahead.lower() or "raise" in lookahead.lower():
                            continue  # Allowed in tooling with explicit failure
                    return False, f"broad_except_forbidden:{rel_path}:line={i}"
                
                # Check for bare 'except:'
                if stripped == "except:":
                    return False, f"broad_except_forbidden:{rel_path}:line={i}"
        
        except (OSError, ValueError, TypeError, KeyError, RuntimeError) as e:
            return False, f"check_no_broad_except_in_critical_paths EXCEPTION: {rel_path}: {type(e).__name__}: {e}"
    
    return True, "no broad-except in critical paths"


def check_no_silent_pass() -> tuple[bool, str]:
    """PART 4A: Check for 'except ...: pass' without ops_warn."""
    repo_root = Path(__file__).resolve().parents[1]
    service_py = repo_root / "clients" / "game_api" / "service.py"
    
    if not service_py.exists():
        return False, "service.py not found"
    
    try:
        content = service_py.read_text(encoding="utf-8")
        lines = content.splitlines()
        
        for i, line in enumerate(lines, 1):
            stripped = line.strip()
            # Check for 'except ...: pass' pattern
            if stripped == "pass" and i > 1:
                prev_line = lines[i-2].strip() if i > 1 else ""
                # Check if previous line is an except clause
                if prev_line.startswith("except"):
                    # Check if there's ops_warn in the except block
                    # Look ahead a few lines for ops_warn
                    found_ops_warn = False
                    for j in range(max(0, i-5), min(len(lines), i+5)):
                        if "ops_warn" in lines[j]:
                            found_ops_warn = True
                            break
                    if not found_ops_warn:
                        return False, f"service.py line {i}: 'except ...: pass' without ops_warn"
        
        return True, "no silent pass without ops_warn"
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as e:
        return False, f"check_no_silent_pass EXCEPTION: {type(e).__name__}: {e}"


# Compile targets (explicit list, no globs)
COMPILE_TARGETS = [
    "clients/game_api/service.py",
    "clients/game_api/ops_signals.py",
    "clients/game_api/refusal_explain.py",
    "scripts/beta_readiness_gate.py",
    "studio/bundle_verify.py",
    "studio/bundle_verify_cli.py",
]


def check_py_compile_targets() -> tuple[bool, str]:
    """LAYER 2A: Check Python syntax for all compile targets (hard gate, FIRST)."""
    repo_root = Path(__file__).resolve().parents[1]
    
    for rel_path in COMPILE_TARGETS:
        file_path = repo_root / rel_path
        if not file_path.exists():
            return False, f"py_compile_failed:{rel_path}:file_not_found"
        
        try:
            result = subprocess.run(
                [sys.executable, "-m", "py_compile", str(file_path)],
                capture_output=True,
                text=True,
                timeout=10,
                cwd=str(repo_root),
            )
            if result.returncode != 0:
                short_err = result.stderr[:100].replace("\n", " ")
                return False, f"py_compile_failed:{rel_path}:{short_err}"
        except subprocess.TimeoutExpired:
            return False, f"py_compile_failed:{rel_path}:TIMEOUT"
        except (OSError, ValueError, RuntimeError) as e:
            return False, f"py_compile_failed:{rel_path}:{type(e).__name__}: {e}"
    
    return True, "py_compile targets OK"


def check_python_syntax() -> tuple[bool, str]:
    """LAYER 4: Check Python syntax for service.py (hard gate)."""
    repo_root = Path(__file__).resolve().parents[1]
    service_py = repo_root / "clients" / "game_api" / "service.py"
    
    if not service_py.exists():
        return False, "service.py not found"
    
    try:
        result = subprocess.run(
            [sys.executable, "-m", "py_compile", str(service_py)],
            capture_output=True,
            text=True,
            timeout=10,
            cwd=str(repo_root),
        )
        if result.returncode != 0:
            return False, f"py_compile failed: {result.stderr[:200]}"
        return True, "python syntax OK (service.py)"
    except subprocess.TimeoutExpired:
        return False, "py_compile TIMEOUT"
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as e:
        return False, f"py_compile EXCEPTION: {type(e).__name__}: {e}"


def check_pytest_collection() -> tuple[bool, str]:
    """LAYER 4: Check pytest collection (hard gate)."""
    repo_root = Path(__file__).resolve().parents[1]
    
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "--collect-only"],
            capture_output=True,
            text=True,
            timeout=60,
            cwd=str(repo_root),
        )
        if result.returncode != 0:
            return False, f"pytest collection FAIL: {result.stderr[:300]}"
        # Check that we collected some tests (not "collected 0 items")
        output = result.stdout + result.stderr
        if "collected 0 items" in output:
            return False, "pytest collected 0 items"
        return True, "pytest collection OK"
    except subprocess.TimeoutExpired:
        return False, "pytest collection TIMEOUT"
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as e:
        return False, f"pytest collection EXCEPTION: {type(e).__name__}: {e}"


def check_explain_registry() -> tuple[bool, str]:
    """LAYER 4: Verify explain_refusal is imported in service.py."""
    repo_root = Path(__file__).resolve().parents[1]
    service_py = repo_root / "clients" / "game_api" / "service.py"
    refusal_explain_py = repo_root / "clients" / "game_api" / "refusal_explain.py"
    
    if not service_py.exists():
        return False, "service.py not found"
    if not refusal_explain_py.exists():
        return False, "refusal_explain.py not found"
    
    try:
        content = service_py.read_text(encoding="utf-8")
        
        # Check for import of explain_refusal
        if "from clients.game_api.refusal_explain import explain_refusal" not in content:
            return False, "explain_refusal not imported in service.py"
        
        return True, "explain registry exists"
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as e:
        return False, f"check_explain_registry EXCEPTION: {type(e).__name__}: {e}"


def check_tests_dir_present() -> tuple[bool, str]:
    """LAYER 3: Verify tests directory exists and contains test files."""
    repo_root = Path(__file__).resolve().parents[1]
    tests_dir = repo_root / "tests"
    
    if not tests_dir.exists() or not tests_dir.is_dir():
        return False, "tests_missing_or_empty:directory_not_found"
    
    # Check for at least one test_*.py file
    test_files = list(tests_dir.glob("test_*.py"))
    if not test_files:
        return False, "tests_missing_or_empty:no_test_files"
    
    return True, f"tests directory OK ({len(test_files)} test files)"


def main() -> int:
    """Run all beta readiness checks (LAYER 2/3/4 order)."""
    checks = [
        ("Py compile targets", check_py_compile_targets),  # LAYER 2A: FIRST
        ("Service structure", check_no_service_structure_corruption),  # LAYER 2B
        ("No broad-except critical", check_no_broad_except_in_critical_paths),  # LAYER 2C
        ("Python syntax", check_python_syntax),  # LAYER 4 (legacy)
        ("Pytest collection", check_pytest_collection),
        ("Tests directory", check_tests_dir_present),  # LAYER 3
        ("Studio bundle verify", check_studio_bundle_verify),
        ("Test runner verdict", check_test_runner_verdict),
        ("No broad-except", check_no_broad_except),  # Legacy check
        ("No silent pass", check_no_silent_pass),
        ("Explain registry", check_explain_registry),
    ]
    
    all_passed = True
    failures = []
    
    for name, check_fn in checks:
        ok, msg = check_fn()
        if ok:
            print(f"[OK] {name}: {msg}")
        else:
            print(f"[FAIL] {name}: {msg}")
            all_passed = False
            failures.append(f"{name}: {msg}")
    
    print("")
    if all_passed:
        print("VERDICT: PASS")
        return 0
    else:
        print(f"VERDICT: FAIL - {len(failures)} check(s) failed")
        for f in failures:
            print(f"  - {f}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
