"""Studio Auth (dev-grade, deterministic).

Design
------
Auth is enabled when a users file exists at:
  <base_workdir>/_auth/users.json

The file format is deterministic JSON (sorted keys), containing:
  {
    "users": {
      "<user_id>": {"password_sha256": "...", "roles": ["user"|"admin"], "disabled": false}
    }
  }

Tokens are deterministic and derived from (user_id, password_sha256):
  token = sha256("aurion:" + user_id + ":" + password_sha256)

This makes the system fully file-based and reproducible. It is NOT intended
to be exposed directly to the public internet without additional hardening.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from typing import Dict, Optional, Tuple


AUTH_DIR = "_auth"
USERS_FILE = "users.json"


@dataclass(frozen=True)
class AuthUser:
    user_id: str
    roles: Tuple[str, ...] = ("user",)
    disabled: bool = False


def _sha256_hex(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def auth_users_path(base_workdir: str) -> str:
    return os.path.join(base_workdir, AUTH_DIR, USERS_FILE)


def auth_enabled(base_workdir: str) -> bool:
    """Return whether auth is enabled.

    Rules (Windows-friendly):
    - If env AURION_AUTH is set, it overrides file detection:
        * '1', 'true', 'on'   -> enabled
        * '0', 'false', 'off' -> disabled
    - Otherwise, auth is enabled when <workdir>/_auth/users.json exists.
    """
    v = (os.environ.get("AURION_AUTH") or "").strip().lower()
    if v in ("1", "true", "on", "yes"):
        return True
    if v in ("0", "false", "off", "no"):
        return False
    return os.path.isfile(auth_users_path(base_workdir))


def _load_users(base_workdir: str) -> Dict[str, dict]:
    path = auth_users_path(base_workdir)
    if not os.path.isfile(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        obj = json.load(f)
    users = obj.get("users") or {}
    if not isinstance(users, dict):
        return {}
    return users


def list_user_ids(base_workdir: str) -> list:
    """Sorted user ids from the auth registry (empty when auth is disabled).

    This is the ONLY sanctioned way to enumerate customer tenants — operator
    surfaces must never scan the filesystem for workdirs.
    """
    if not auth_enabled(base_workdir):
        return []
    return sorted(_load_users(base_workdir).keys())


def auth_has_any_user(base_workdir: str) -> bool:
    """Return True iff at least one user exists in the auth store."""
    if not auth_enabled(base_workdir):
        return False
    users = _load_users(base_workdir)
    return len(users) > 0


def read_invite_code(base_workdir: str) -> Optional[str]:
    """Read the current invite code.

    Sources (first non-empty wins):
      - ENV: AURION_STUDIO_INVITE_CODE
      - file: <workdir>/_auth/invite_code.txt

    This is *ops* configuration (not truth scope).
    """
    env_code = os.environ.get("AURION_STUDIO_INVITE_CODE")
    if isinstance(env_code, str) and env_code.strip():
        return env_code.strip()
    p = os.path.join(base_workdir, "_auth", "invite_code.txt")
    if not os.path.exists(p):
        return None
    try:
        with open(p, "r", encoding="utf-8") as f:
            s = f.read().strip()
    except OSError:
        return None
    if not s:
        return None
    return s


def invite_required_for_register(base_workdir: str) -> bool:
    """Invite is required if there is already at least one existing user."""
    return auth_has_any_user(base_workdir)


def register_user(
    base_workdir: str,
    user_id: str,
    password: str,
    invite_code: Optional[str],
) -> dict:
    """Register a user.

    Bootstrap rule:
      - If auth store exists but contains no users, the first registered user
        becomes admin and no invite is required.
      - Otherwise an invite code is required if configured.

    Returns the created user record (without password) including token.
    Raises ValueError on contract errors.
    """
    if not isinstance(user_id, str) or not user_id.strip():
        raise ValueError("invalid_user_id")
    if not isinstance(password, str) or not password:
        raise ValueError("invalid_password")
    user_id = user_id.strip()

    if not auth_enabled(base_workdir):
        raise ValueError("auth_disabled")

    users = _load_users(base_workdir)
    if user_id in users:
        raise ValueError("user_exists")

    if len(users) == 0:
        # First-user bootstrap: admin by default.
        return create_user(base_workdir, user_id=user_id, password=password, roles=["admin", "user"])

    expected = read_invite_code(base_workdir)
    if isinstance(expected, str) and expected:
        if not isinstance(invite_code, str) or invite_code.strip() != expected:
            raise ValueError("invalid_invite_code")

    return create_user(base_workdir, user_id=user_id, password=password, roles=["user"])


def _write_users(base_workdir: str, users: Dict[str, dict]) -> None:
    adir = os.path.join(base_workdir, AUTH_DIR)
    os.makedirs(adir, exist_ok=True)
    path = os.path.join(adir, USERS_FILE)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"users": users}, f, ensure_ascii=False, sort_keys=True, indent=2)


def token_for(user_id: str, password_sha256: str) -> str:
    # Deterministic token.
    return _sha256_hex("aurion:" + user_id + ":" + password_sha256)


def password_sha256(password: str) -> str:
    return _sha256_hex(password)


def verify_token(base_workdir: str, token: str) -> Optional[AuthUser]:
    if not token:
        return None
    users = _load_users(base_workdir)
    for uid, rec in users.items():
        ps = (rec or {}).get("password_sha256")
        if not isinstance(ps, str) or not ps:
            continue
        if token_for(uid, ps) == token:
            roles = tuple((rec or {}).get("roles") or ["user"])
            disabled = bool((rec or {}).get("disabled"))
            if disabled:
                return None
            return AuthUser(user_id=uid, roles=roles, disabled=False)
    return None


def create_user(base_workdir: str, user_id: str, password: str, roles=None, disabled: bool = False) -> dict:
    """Create/update a user deterministically. Returns the user record (without password)."""
    if roles is None:
        roles = ["user"]
    users = _load_users(base_workdir)
    users[user_id] = {
        "password_sha256": password_sha256(password),
        "roles": list(roles),
        "disabled": bool(disabled),
    }
    _write_users(base_workdir, users)
    rec = dict(users[user_id])
    rec.pop("password_sha256", None)
    rec["user_id"] = user_id
    rec["token"] = token_for(user_id, users[user_id]["password_sha256"])
    return rec


def login(base_workdir: str, user_id: str, password: str) -> Optional[str]:
    users = _load_users(base_workdir)
    rec = users.get(user_id)
    if not isinstance(rec, dict):
        return None
    if bool(rec.get("disabled")):
        return None
    ps = rec.get("password_sha256")
    if not isinstance(ps, str) or not ps:
        return None
    if password_sha256(password) != ps:
        return None
    return token_for(user_id, ps)


def resolve_user_workdir(base_workdir: str, user_id: str) -> str:
    """Maps a user_id to a per-user work_root."""
    # Keep user id filesystem-safe-ish (no path traversal).
    safe = user_id.replace("\\", "_").replace("/", "_").replace("..", "_")
    return os.path.join(base_workdir, "users", safe)
