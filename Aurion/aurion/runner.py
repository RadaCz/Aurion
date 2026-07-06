
import os, json
from aurion_core.runtime import run as core_run
from aurion.extensions.registry import register_validator, register_criteria

def _is_safe_relpath(rel: str) -> bool:
    if rel is None:
        return False
    rel = rel.replace("\\", "/")
    if rel.startswith("/") or rel.startswith("\\"):
        return False
    if ":" in rel:
        return False
    parts = [p for p in rel.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        return False
    return True

def _file_exists_val(relpath):
    def _fn(wd):
        return {"ok": os.path.exists(os.path.join(wd, relpath))}
    return _fn

def _file_exists(relpath):
    def _fn(wd):
        return os.path.exists(os.path.join(wd, relpath))
    return _fn

def _sha256_file(path):
    """Compute SHA256 hash of file (deterministic)."""
    import hashlib
    if not os.path.exists(path):
        return None
    try:
        with open(path, "rb") as f:
            h = hashlib.sha256()
            h.update(f.read())
            return h.hexdigest()
    except (OSError, IOError):
        return None

def _sha256_hex(data):
    """Compute SHA256 hex digest of bytes/string (deterministic)."""
    import hashlib
    h = hashlib.sha256()
    if isinstance(data, str):
        h.update(data.encode("utf-8"))
    else:
        h.update(data)
    return h.hexdigest()

def _write_audit_error(workdir, event_type, error_msg, context=None):
    """Write audit error to criteria_errors.jsonl (ROI FIX 3: no silent failures)."""
    audit_path = os.path.join(workdir, ".aurion", "logs", "criteria_errors.jsonl")
    audit_dir = os.path.dirname(audit_path)
    try:
        os.makedirs(audit_dir, exist_ok=True)
        event = {
            "event_type": event_type,
            "error": error_msg,
        }
        if context:
            event.update(context)
        with open(audit_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(event, sort_keys=True, ensure_ascii=False) + "\n")
    except (OSError, IOError):
        # Last resort: can't even write audit, but at least don't crash
        pass

def _artifact_written(relpath):
    """Check if artifact exists in work_root or repo_root (deterministic).
    
    ROI FIX 2: Uses SHA256 hash of relpath for filename (no collisions).
    ROI FIX 3: No silent failures - writes audit on error, returns False.
    """
    def _fn(wd):
        # Try work_root first, then repo_root (parent of aurion/)
        work_path = os.path.join(wd, relpath)
        artifact_path = None
        if os.path.exists(work_path):
            artifact_path = work_path
        else:
            # Try repo_root: find aurion/ parent
            repo_root = wd
            while repo_root != os.path.dirname(repo_root):  # Not at root
                if os.path.exists(os.path.join(repo_root, "aurion")):
                    repo_path = os.path.join(repo_root, relpath)
                    if os.path.exists(repo_path):
                        artifact_path = repo_path
                        break
                repo_root = os.path.dirname(repo_root)
        
        if artifact_path is None:
            return False
        
        # ROI FIX 2: Use SHA256 hash of relpath for filename (deterministic, no collisions)
        relpath_hash = _sha256_hex(relpath.encode("utf-8"))[:16]
        hash_info_path = os.path.join(wd, ".aurion", "artifact_hashes", relpath_hash + ".json")
        hash_info_dir = os.path.dirname(hash_info_path)
        
        try:
            os.makedirs(hash_info_dir, exist_ok=True)
        except OSError as e:
            _write_audit_error(wd, "ARTIFACT_HASH_DIR_CREATE_FAIL", str(e), {"relpath": relpath})
            return False
        
        # Load previous hash if exists
        hash_before = None
        if os.path.exists(hash_info_path):
            try:
                with open(hash_info_path, "r", encoding="utf-8") as f:
                    prev_info = json.load(f)
                    hash_before = prev_info.get("hash_after")
            except (OSError, ValueError, TypeError, json.JSONDecodeError) as e:
                _write_audit_error(wd, "ARTIFACT_HASH_READ_FAIL", str(e), {"relpath": relpath, "path": hash_info_path})
                return False
        
        # Compute current hash
        hash_after = _sha256_file(artifact_path)
        if hash_after is None:
            _write_audit_error(wd, "ARTIFACT_HASH_COMPUTE_FAIL", "Could not compute hash", {"relpath": relpath, "path": artifact_path})
            return False
        
        # Save hash info
        hash_info = {
            "artifact": relpath,  # Store original relpath
            "hash_before": hash_before,
            "hash_after": hash_after,
        }
        try:
            with open(hash_info_path, "w", encoding="utf-8") as f:
                json.dump(hash_info, f, sort_keys=True, ensure_ascii=False)
        except (OSError, IOError) as e:
            _write_audit_error(wd, "ARTIFACT_HASH_WRITE_FAIL", str(e), {"relpath": relpath, "path": hash_info_path})
            return False
        
        return True
    return _fn

def _status_field_equals(expr):
    """Check if stack_status.json field equals value (deterministic).
    
    Format: <jsonpath>=<value> or <jsonpath>==<value>
    Example: processes.studio.alive==true
    Supports: boolean (true/false), numbers, strings
    """
    def _fn(wd):
        try:
            # Parse expression: field==value or field=value
            if "==" in expr:
                field_path, expected_value = expr.split("==", 1)
            elif "=" in expr:
                field_path, expected_value = expr.split("=", 1)
            else:
                return False
            
            field_path = field_path.strip()
            expected_value = expected_value.strip().lower()
            
            # Load stack_status.json from work_root/.aurion/status/
            status_path = os.path.join(wd, ".aurion", "status", "stack_status.json")
            if not os.path.exists(status_path):
                return False
            
            with open(status_path, "r", encoding="utf-8") as f:
                status = json.load(f)
            
            # Navigate JSON path (simple dot notation)
            value = status
            for part in field_path.split("."):
                if not isinstance(value, dict):
                    return False
                value = value.get(part)
                if value is None:
                    return False
            
            # Compare (deterministic: handle boolean, number, string)
            if isinstance(value, bool):
                # Boolean comparison: "true" or "false"
                if expected_value == "true":
                    return value is True
                elif expected_value == "false":
                    return value is False
                else:
                    return False
            elif isinstance(value, (int, float)):
                # Numeric comparison
                try:
                    expected_num = float(expected_value) if "." in expected_value else int(expected_value)
                    return value == expected_num
                except ValueError:
                    return False
            else:
                # String comparison (case-insensitive for consistency)
                return str(value).lower() == expected_value
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            return False
    return _fn

def _status_scoreboard_field_equals(expr):
    """Check if scoreboard.json field equals value (deterministic).
    
    Format: <jsonpath>=<value> or <jsonpath>==<value>
    Example: oracle.responses_unprocessed_total==0
    Supports: boolean (true/false), numbers, strings
    """
    def _fn(wd):
        try:
            # Parse expression: field==value or field=value
            if "==" in expr:
                field_path, expected_value = expr.split("==", 1)
            elif "=" in expr:
                field_path, expected_value = expr.split("=", 1)
            else:
                return False
            
            field_path = field_path.strip()
            expected_value = expected_value.strip().lower()
            
            # Load scoreboard.json from work_root/.aurion/status/
            scoreboard_path = os.path.join(wd, ".aurion", "status", "scoreboard.json")
            if not os.path.exists(scoreboard_path):
                return False
            
            with open(scoreboard_path, "r", encoding="utf-8") as f:
                scoreboard = json.load(f)
            
            # Navigate JSON path (simple dot notation)
            value = scoreboard
            for part in field_path.split("."):
                if not isinstance(value, dict):
                    return False
                value = value.get(part)
                if value is None:
                    return False
            
            # Compare (deterministic: handle boolean, number, string)
            if isinstance(value, bool):
                if expected_value == "true":
                    return value is True
                elif expected_value == "false":
                    return value is False
                else:
                    return False
            elif isinstance(value, (int, float)):
                try:
                    expected_num = float(expected_value) if "." in expected_value else int(expected_value)
                    return value == expected_num
                except ValueError:
                    return False
            else:
                return str(value).lower() == expected_value
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            return False
    return _fn

def _status_scoreboard_field_increased(field_path):
    """Check if scoreboard field increased (delta criteria, requires before/after snapshots).
    
    This criterion requires scoreboard_before and scoreboard_after to be set in runner context.
    Format: <jsonpath>
    Example: roadmap_done_markers_count
    """
    def _fn(wd):
        # This criterion requires runner context (before/after snapshots)
        # For now, return False if snapshots not available
        # The actual evaluation happens in backlog_loop_cli with snapshots
        return False
    return _fn

def _no_timestamps_validator(workdir, scope):
    target = workdir if scope == "workdir" else os.path.join(workdir, scope)
    if not os.path.isdir(target):
        return {"ok": True}
    bad = []
    for fn in sorted(os.listdir(target)):
        if not fn.lower().endswith(".json"):
            continue
        path = os.path.join(target, fn)
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            for k in ("created_at", "updated_at"):
                if k in data and str(data[k]).strip() not in ("", "0", "null", "None"):
                    bad.append(f"{scope}/{fn}:{k}")
        except (OSError, ValueError, TypeError) as e:
            bad.append(f"{scope}/{fn}:unreadable:{type(e).__name__}")
    return {"ok": len(bad) == 0, "bad": bad}

def _register_dynamic_from_contract(contract_path):
    with open(contract_path, "r", encoding="utf-8") as f:
        c = json.load(f)

    for name in c.get("validation_set", []):
        if isinstance(name, str) and name.startswith("file_exists:"):
            rel = name.split(":", 1)[1]
            if not _is_safe_relpath(rel):
                # deterministic hard fail via validator always false
                register_validator(name, lambda wd: {"ok": False})
            else:
                register_validator(name, _file_exists_val(rel))

    for name in c.get("success_criteria", []):
        if isinstance(name, str) and name.startswith("file_exists:"):
            rel = name.split(":", 1)[1]
            if not _is_safe_relpath(rel):
                register_criteria(name, lambda wd: False)
            else:
                register_criteria(name, _file_exists(rel))
        elif isinstance(name, str) and name.startswith("artifact_written:"):
            rel = name.split(":", 1)[1]
            if not _is_safe_relpath(rel):
                register_criteria(name, lambda wd: False)
            else:
                register_criteria(name, _artifact_written(rel))
        elif isinstance(name, str) and name.startswith("status_field_equals:"):
            expr = name.split(":", 1)[1]
            register_criteria(name, _status_field_equals(expr))
        elif isinstance(name, str) and name.startswith("status_scoreboard_field_equals:"):
            expr = name.split(":", 1)[1]
            register_criteria(name, _status_scoreboard_field_equals(expr))
        elif isinstance(name, str) and name.startswith("status_scoreboard_field_increased:"):
            field_path = name.split(":", 1)[1]
            register_criteria(name, _status_scoreboard_field_increased(field_path))

    for name in c.get("validation_set", []):
        if isinstance(name, str) and name.startswith("no_timestamps:"):
            scope = name.split(":", 1)[1]
            if not _is_safe_relpath(scope) and scope != "workdir":
                register_validator(name, lambda wd: {"ok": False, "bad": ["unsafe_scope"]})
            else:
                register_validator(name, lambda wd, _scope=scope: _no_timestamps_validator(wd, _scope))

def load_default_extensions():
    register_validator("noop", lambda wd: {"ok": True})
    register_criteria("always", lambda wd: True)

def run_contract(contract_path, workdir, load_defaults=False):
    if load_defaults:
        load_default_extensions()
    _register_dynamic_from_contract(contract_path)
    return core_run(contract_path, workdir)
