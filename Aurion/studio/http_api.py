
"""
Minimal Studio HTTP API (no external deps) + static UI.

API endpoints (GET):
  /orders
  /orders/<order_id>/runs
  /orders/<order_id>/advance?auto_payment=1
  /orders/<order_id>/advance_to_full?auto_payment=1
  /orders/<order_id>/export?stage=FULL_READY&latest=1&out=exports/<name>.zip
  /orders/<order_id>/download?stage=FULL_READY&latest=1&out=exports/<name>.zip  (returns zip bytes)

API endpoints (POST):
  /intake   -> create order (optionally run E2E)
  /pay      -> simulate payment for an order (optionally run E2E)
  /catalog  -> list templates + option schema
  /backlog  -> process all orders (backlog worker)

UI:
  /           -> studio/ui/index.html
  /ui         -> studio/ui/index.html
  /ui/<file>  -> files under studio/ui/

Deterministic behavior:
- JSON outputs are sort_keys=True
- directory traversal sorted in underlying API
- export bundles are deterministic zips (fixed timestamps in studio.api)
"""
import json, os, mimetypes
import hashlib
from typing import Optional, Set
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs, unquote

from pathlib import Path
from aurion_core.canonical_json import canonical_dumps as _canonical_dumps

from studio.api import list_orders, list_runs, latest_run, export_run_bundle
from studio.catalog import template_ids, normalize_options, list_templates, featured_template_id
from studio.generators import generator_status, generator_meta
from studio.intake import create_order_from_template, deterministic_order_id
from studio.e2e import run_e2e
from studio.backlog import process_backlog
from studio.machine import advance, advance_to_full
from studio.deliverables import list_deliverables, find_deliverable
from studio.auth import (
    auth_enabled,
    auth_has_any_user,
    read_invite_code,
    register_user,
    verify_token,
    resolve_user_workdir,
)

from studio.order_lifecycle import read_orders_status, mark_stage, get_stage

def _studio_entitlements_path(workdir: str) -> str:
    return os.path.join(workdir, ".aurion", "status", "studio_entitlements.json")


def _read_studio_entitlements(*, workdir: str) -> dict:
    p = _studio_entitlements_path(workdir)
    try:
        if not os.path.isfile(p):
            return {}
        obj = json.loads(open(p, "r", encoding="utf-8").read())
        if isinstance(obj, dict):
            return obj
        return {}
    except (OSError, UnicodeDecodeError, ValueError, TypeError, json.JSONDecodeError):
        return {}


def _write_studio_entitlements(*, workdir: str, entitlements: dict) -> None:
    p = _studio_entitlements_path(workdir)
    try:
        _atomic_write_text(p, json.dumps(entitlements, sort_keys=True, separators=(",", ":")))
    except (OSError, UnicodeDecodeError, ValueError, TypeError):
        return


def _stage_requires_payment(stage: str) -> bool:
    s = str(stage or "")
    return s.startswith("FULL")


def _entitlement_for(*, workdir: str, order_id: str) -> dict:
    ent = _read_studio_entitlements(workdir=workdir)
    rec = ent.get(str(order_id)) if isinstance(ent, dict) else None
    if not isinstance(rec, dict):
        # Contract: entitlements file is the single source of truth for FULL gating.
        # If it doesn't exist (or doesn't contain an order record), treat as unpaid.
        return {"paid": False, "stage_allowed": ["DEMO_READY"]}
    paid = bool(rec.get("paid") is True)
    stage_allowed = rec.get("stage_allowed")
    if not isinstance(stage_allowed, list) or not all(isinstance(x, str) for x in stage_allowed):
        stage_allowed = ["DEMO_READY"]
    return {"paid": paid, "stage_allowed": list(stage_allowed)}


def _set_entitlement_paid(*, workdir: str, order_id: str, paid: bool) -> dict:
    ent = _read_studio_entitlements(workdir=workdir)
    if not isinstance(ent, dict):
        ent = {}
    rec = {
        "paid": bool(paid),
        "stage_allowed": ["DEMO_READY", "FULL_READY"] if bool(paid) else ["DEMO_READY"],
    }
    ent[str(order_id)] = rec
    _write_studio_entitlements(workdir=workdir, entitlements=ent)
    return rec


def _check_entitlement_for_stage(*, workdir: str, order_id: str, stage: str) -> dict:
    """Return {ok, code, reason, paid, stage_allowed} for a requested order stage."""
    rec = _entitlement_for(workdir=workdir, order_id=order_id)
    paid = bool(rec.get("paid") is True)
    allowed = rec.get("stage_allowed")
    if not isinstance(allowed, list):
        allowed = ["DEMO_READY"]
    st = str(stage or "")
    # DEMO is free by default.
    if not _stage_requires_payment(st):
        return {"ok": True, "code": "", "reason": "", "paid": paid, "stage_allowed": allowed}
    # FULL requires payment + stage allowed.
    if st not in set(allowed):
        return {"ok": False, "code": "payment_required", "reason": "stage_not_allowed", "paid": paid, "stage_allowed": allowed}
    if not paid:
        return {"ok": False, "code": "payment_required", "reason": "not_paid", "paid": paid, "stage_allowed": allowed}
    return {"ok": True, "code": "", "reason": "", "paid": paid, "stage_allowed": allowed}


def _studio_trust_audit_log_path(workdir: str) -> str:
    return os.path.join(workdir, ".aurion", "logs", "studio_trust_audit.jsonl")


def _studio_trust_audit_counter_path(workdir: str) -> str:
    return os.path.join(workdir, ".aurion", "status", "studio_trust_audit_counter.json")


def _atomic_write_text(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def _next_studio_trust_audit_counter(*, workdir: str) -> int:
    """Monotonic audit counter (runtime-only). No time-based fields."""
    p = _studio_trust_audit_counter_path(workdir)
    n = 0
    try:
        if os.path.isfile(p):
            obj = json.loads(open(p, "r", encoding="utf-8").read())
            if isinstance(obj, dict):
                v = obj.get("counter")
                if isinstance(v, int) and v >= 0:
                    n = v
    except (OSError, UnicodeDecodeError, ValueError, TypeError, json.JSONDecodeError):
        n = 0
    n2 = n + 1
    try:
        _atomic_write_text(p, json.dumps({"counter": n2}, sort_keys=True, separators=(",", ":")))
    except (OSError, UnicodeDecodeError, ValueError, TypeError):
        # If counter update fails, still return a best-effort monotonic value.
        return n2
    return n2


def _append_studio_trust_audit_jsonl(*, workdir: str, rec: dict) -> None:
    path = _studio_trust_audit_log_path(workdir)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        line = json.dumps(rec, sort_keys=True, separators=(",", ":")) + "\n"
        with open(path, "a", encoding="utf-8") as f:
            f.write(line)
    except (OSError, UnicodeDecodeError, ValueError, TypeError):
        return


def _studio_verify_latest_obj(*, workdir: str) -> dict:
    """Shared verification logic for /studio/verify/latest and server-side download/export gates."""
    from tools.studio_trust_gate_proof import verify_studio_trust_gate_v2

    verify = verify_studio_trust_gate_v2(work_root=Path(workdir).resolve())
    ok = bool(isinstance(verify, dict) and verify.get("ok") is True)
    reason = ""
    if isinstance(verify, dict):
        rv = verify.get("reason")
        if isinstance(rv, str) and rv:
            reason = rv
    receipt_h = ""
    computed_h = ""
    if isinstance(verify, dict):
        a = verify.get("receipt_manifest_sha256")
        b = verify.get("manifest_sha256")
        if isinstance(a, str):
            receipt_h = a
        if isinstance(b, str):
            computed_h = b

    return {
        "verify": verify,
        "ok": ok,
        "reason": reason,
        "receipt_manifest_sha256": receipt_h,
        "manifest_sha256": computed_h,
    }


def _is_admin(user) -> bool:
    try:
        return user is not None and ("admin" in set(getattr(user, "roles", []) or []))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
        return False


def _bearer_token(headers) -> str:
    h = headers.get("Authorization") or ""
    if not h:
        return ""
    parts = h.split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return ""



def _generator_meta_json(meta):
    """Convert GeneratorMeta dataclass to a JSON-safe dict."""
    if meta is None:
        return None
    try:
        return {"scaffold_only": bool(getattr(meta, "scaffold_only")), "note": str(getattr(meta, "note"))}
    except (AttributeError, TypeError, ValueError):
        return None
def _json_bytes(obj, code=200):
    b = json.dumps(obj, indent=2, sort_keys=True).encode("utf-8")
    return code, b, "application/json; charset=utf-8"

def _file_bytes(path, code=200):
    with open(path, "rb") as f:
        b = f.read()
    mt = mimetypes.guess_type(path)[0] or "application/octet-stream"
    if mt.startswith("text/"):
        mt += "; charset=utf-8"
    return code, b, mt

def _is_safe_relpath(rel: str) -> bool:
    rel = rel.replace("\\", "/")
    parts = [p for p in rel.split("/") if p]
    if not parts:
        return False
    if any(p in ("..", ".") for p in parts):
        return False
    if ":" in rel or rel.startswith("/") or rel.startswith("\\"):
        return False
    return True


def _studio_api_errors_log_path(workdir: str) -> str:
    return os.path.join(workdir, ".aurion", "logs", "studio_api_errors.jsonl")


def _append_studio_api_error_jsonl(*, workdir: str, rec: dict) -> None:
    path = _studio_api_errors_log_path(workdir)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        line = json.dumps(rec, sort_keys=True, separators=(",", ":")).encode("utf-8").decode("utf-8") + "\n"
        with open(path, "a", encoding="utf-8") as f:
            f.write(line)
    except (OSError, UnicodeDecodeError, ValueError, TypeError):
        return

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def handle_one_request(self) -> None:
        """Prevent "remote end closed" by returning a deterministic 500 payload.

        Keep the rescue clause explicit (no broad exception handlers).
        """
        try:
            return super().handle_one_request()
        except (OSError, UnicodeDecodeError, ValueError, TypeError, KeyError, RuntimeError, AssertionError, json.JSONDecodeError) as e:
            path = str(getattr(self, "path", "") or "")
            meth = str(getattr(self, "command", "") or "")
            msg = f"{e.__class__.__name__}: {e}"
            h = hashlib.sha256(f"{meth}|{path}|{msg}".encode("utf-8")).hexdigest()
            error_id = h[:12]
            try:
                _append_studio_api_error_jsonl(
                    workdir=str(getattr(self.server, "workdir", "") or ""),
                    rec={
                        "schema": "studio_api_error_v1",
                        "error_id": error_id,
                        "method": meth,
                        "path": path,
                        "error_type": e.__class__.__name__,
                        "error": str(e),
                    },
                )
            except (OSError, ValueError, TypeError):
                return
            try:
                code, b, mt = _json_bytes({"ok": False, "error": "internal_error", "error_id": error_id}, code=500)
                origin = self._cors_allowed_origin()
                self.send_response(code)
                self.send_header("Content-Type", mt)
                if origin:
                    self.send_header("Access-Control-Allow-Origin", origin)
                    self.send_header("Vary", "Origin")
                    self.send_header("Access-Control-Allow-Credentials", "true")
                self.end_headers()
                self.wfile.write(b)
            except (OSError, ValueError, TypeError):
                return

    def do_OPTIONS(self):
        # CORS preflight support for local portal pages (7070) and local UIs.
        origin = self._cors_allowed_origin()
        self.send_response(204)
        if origin:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Authorization,Content-Type,X-AURION-TOKEN")
            self.send_header("Access-Control-Allow-Credentials", "true")
        self.end_headers()

    def _origin_trusted(self) -> bool:
        """Shared write-guard policy for browser-originated state changes.

        Contract (works with auth ON and OFF):
        - no Origin header       -> trusted (CLI / server-to-server clients)
        - same-origin            -> trusted
        - explicitly configured  -> trusted (AURION_WEB_CORS_ORIGINS or the
          local default allowlist — the same source _cors_allowed_origin uses)
        - anything else          -> NOT trusted; callers must reject with 403
          `forbidden_origin` BEFORE resolving owners, reading orders or
          writing anything, and without leaking resource existence.

        Note: this is a request-side CSRF boundary. CORS response headers are
        a browser hint and are deliberately NOT used as the control here.
        """
        origin = str(self.headers.get("Origin") or "").strip()
        if not origin:
            return True
        host = str(self.headers.get("Host") or "").strip()
        if host and origin.lower() in (f"http://{host.lower()}", f"https://{host.lower()}"):
            return True
        return self._cors_allowed_origin() is not None

    def _cors_allowed_origin(self) -> Optional[str]:
        origin = str(self.headers.get("Origin") or "").strip()
        if not origin:
            return None
        raw = str(os.environ.get("AURION_WEB_CORS_ORIGINS", "")).strip()
        if raw:
            allow: Set[str] = {o.strip() for o in raw.split(",") if o.strip()}
        else:
            allow = {
                "http://127.0.0.1:7070",
                "http://localhost:7070",
                "http://127.0.0.1:8080",
                "http://localhost:8080",
                "http://127.0.0.1:8098",
                "http://localhost:8098",
            }
        return origin if origin in allow else None

    def _read_body_json(self, *, max_bytes: int = 262144) -> dict:
        """Read request body as JSON dict (deterministic; no broad exceptions).

        Raises:
          - ValueError/TypeError/json.JSONDecodeError on invalid payload
          - OSError on IO issues
        """
        ln_raw = self.headers.get('Content-Length')
        ln = int(str(ln_raw or '0'))
        if ln <= 0:
            return {}
        if ln > int(max_bytes):
            raise ValueError('body_too_large')
        raw = self.rfile.read(ln)
        obj = json.loads(raw.decode('utf-8'))
        if not isinstance(obj, dict):
            raise TypeError('json_body_not_object')
        return obj

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)
        base_workdir = self.server.workdir

        # Backward-compatible API prefix. Older docs/tools assume /api/... even
        # though this minimal server historically served routes at root.
        # We treat /api/<x> as alias for /<x>.
        if path.startswith("/api/"):
            path = path[len("/api"):]
            if not path:
                path = "/"

        # Auth (optional): enabled if <base_workdir>/_auth/users.json exists.
        user = None
        if auth_enabled(base_workdir):
            # Allow UI + auth + health endpoints without auth.
            # Health is used by local status/dashboard pages and smoke probes.
            if not (path.startswith("/ui") or path in ("/", "/auth/whoami", "/preflight", "/health")):
                tok = _bearer_token(self.headers)
                user = verify_token(base_workdir, tok)
                if user is None:
                    code, b, ct = _json_bytes({"error": "unauthorized"}, 401)
                    return self._send(code, b, ct)
        # Resolve per-user workdir when authenticated; otherwise use base.
        workdir = resolve_user_workdir(base_workdir, user.user_id) if user else base_workdir

        # Operator queue (A2): admin-only cross-tenant projection. Receives the
        # BASE workdir — customer workdirs are resolved via the verified user
        # registry inside the operator layer, never from the URL.
        if path.startswith("/agent/operator/"):
            from studio.agent_service_api_v1 import route_operator_get
            try:
                r = route_operator_get(
                    base_workdir,
                    path,
                    auth_on=auth_enabled(base_workdir),
                    is_admin=_is_admin(user),
                    query=qs,
                )
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, json.JSONDecodeError, UnicodeDecodeError):
                # Customer-safe: stable code only, never exception text.
                code, b, ct = _json_bytes({"status": "error", "code": "internal_error"}, 500)
                return self._send(code, b, ct)
            if r is not None:
                code, b, ct, extra = r
                return self._send(code, b, ct, extra_headers=extra)

        # Agent service (AGENT_SERVICE_MVP): customer status + verified bundle download.
        if path.startswith("/agent/"):
            from studio.agent_service_api_v1 import route_agent_get
            try:
                r = route_agent_get(workdir, path)
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, json.JSONDecodeError, UnicodeDecodeError):
                # Customer-safe: stable code only, never exception text.
                code, b, ct = _json_bytes({"status": "error", "code": "internal_error"}, 500)
                return self._send(code, b, ct)
            if r is not None:
                code, b, ct, extra = r
                return self._send(code, b, ct, extra_headers=extra)

        if path == "/studio/verify/latest":
            try:
                # Trust gate V2: verify manifest hash matches receipt claim.
                # Reads only from runtime workdir.
                v = _studio_verify_latest_obj(workdir=workdir)
                ctr = _next_studio_trust_audit_counter(workdir=workdir)
                _append_studio_trust_audit_jsonl(
                    workdir=workdir,
                    rec={
                        "schema": "studio_trust_audit_v1",
                        "seq": int(ctr),
                        "action": "verify_latest",
                        "ok": bool(v.get("ok")),
                        "manifest_sha256_receipt": str(v.get("receipt_manifest_sha256") or ""),
                        "manifest_sha256_computed": str(v.get("manifest_sha256") or ""),
                        "reason": str(v.get("reason") or ""),
                    },
                )
                code, b, ct = _json_bytes({"status": "ok", "verify": v.get("verify")}, 200)
                return self._send(code, b, ct)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
                code, b, ct = _json_bytes({"status": "error", "error": "verify_failed"}, 500)
                return self._send(code, b, ct)

        if path == "/studio/orders/status":
            try:
                st = read_orders_status(workdir=workdir)
                ent = _read_studio_entitlements(workdir=workdir)
                code, b, ct = _json_bytes({"status": "ok", "orders_status": st, "entitlements": ent}, 200)
                return self._send(code, b, ct)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
                code, b, ct = _json_bytes({"status": "error", "error": "orders_status_failed"}, 500)
                return self._send(code, b, ct)

        
        # Compatibility alias (create order):
        # POST /studio/order/create  body: {template_id, options?, order_id?}
        if path == "/studio/order/create":
            try:
                raw = self._read_body_json(max_bytes=256 * 1024)
                template_id = str((raw or {}).get("template_id") or "")
                options = (raw or {}).get("options")
                order_id_in = (raw or {}).get("order_id")
                if not template_id:
                    code, b, ct = _json_bytes({"status": "fail", "reason": "missing_template_id"}, 400)
                    return self._send(code, b, ct)
                if options is not None and not isinstance(options, dict):
                    code, b, ct = _json_bytes({"status": "fail", "reason": "invalid_options"}, 400)
                    return self._send(code, b, ct)
                oid = str(order_id_in or "")
                # Create order via MVP flow (deterministic ID if order_id absent).
                from studio.mvp_order_flow_v1 import create_order_mvp
                from studio.receipt_bundle_v1 import write_receipt_bundle_zip

                res = create_order_mvp(repo_root=None, workdir=Path(str(workdir)), template_id=template_id, options=options or {}, order_id=oid or None)
                order_id = str(res.get("order_id") or "")
                # Payment adapter stub: write unpaid payment record.
                pay_dir = Path(workdir) / "payments"
                pay_dir.mkdir(parents=True, exist_ok=True)
                pay_path = pay_dir / f"{order_id}.json"
                if not pay_path.exists():
                    pay_path.write_text(json.dumps({"schema":"payment_stub_v1","order_id":order_id,"status":"unpaid"}, sort_keys=True, ensure_ascii=False, separators=(",",":")).strip() + "\n", encoding="utf-8")
                # Receipt bundle (deterministic zip) written into workdir/exports.
                rb = write_receipt_bundle_zip(workdir=str(workdir), order_id=order_id)
                code, b, ct = _json_bytes({"status": "ok", "order_id": order_id, "receipt_bundle": rb}, 200)
                return self._send(code, b, ct)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
                code, b, ct = _json_bytes({"status": "error", "error": "order_create_failed"}, 500)
                return self._send(code, b, ct)

# Compatibility alias (single-order status):
        # GET /studio/order/status?order_id=<id>
        if path == "/studio/order/status":
            order_id = (qs.get("order_id", [""]) or [""])[0]
            oid = str(order_id or "")
            if not oid:
                code, b, ct = _json_bytes({"status": "fail", "reason": "missing_order_id"}, 400)
                return self._send(code, b, ct)
            try:
                st_all = read_orders_status(workdir=workdir)
                st = st_all.get(oid, {})
                order_path = os.path.join(workdir, "orders", f"{oid}.json")
                pay_path = os.path.join(workdir, "payments", f"{oid}.json")
                order_obj = json.loads(Path(order_path).read_text(encoding="utf-8")) if os.path.isfile(order_path) else {}
                pay_obj = json.loads(Path(pay_path).read_text(encoding="utf-8")) if os.path.isfile(pay_path) else {}
                from studio.ai_mode_status import read_ai_mode
                ai_mode = read_ai_mode(workdir, oid)
                code, b, ct = _json_bytes({"status": "ok", "order_id": oid, "stage": st.get("stage") if isinstance(st, dict) else "", "order": order_obj, "payment": pay_obj, "ai_mode": ai_mode}, 200)
                return self._send(code, b, ct)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
                code, b, ct = _json_bytes({"status": "error", "error": "order_status_failed"}, 500)
                return self._send(code, b, ct)

        # v223: Reproduce deterministic deliverable inside runtime work_root.
        # GET /studio/orders/<id>/reproduce?seed=<int>
        if path.startswith("/studio/orders/") and path.endswith("/reproduce"):
            order_id = path[len("/studio/orders/") : -len("/reproduce")].strip("/")
            seed_raw = (qs.get("seed", ["0"]) or ["0"])[0]
            try:
                seed = int(str(seed_raw))
            except (ValueError, TypeError):
                seed = 0
            try:
                from studio.order_lifecycle import reproduce_latest_deliverable

                rep = reproduce_latest_deliverable(workdir=workdir, order_id=str(order_id), seed=int(seed))
                v = _studio_verify_latest_obj(workdir=workdir)

                ctr = _next_studio_trust_audit_counter(workdir=workdir)
                _append_studio_trust_audit_jsonl(
                    workdir=workdir,
                    rec={
                        "schema": "studio_trust_audit_v1",
                        "seq": int(ctr),
                        "action": "reproduce",
                        "order_id": str(order_id),
                        "stage": str(rep.get("stage") or ""),
                        "paid": bool(_entitlement_for(workdir=workdir, order_id=str(order_id)).get("paid") is True),
                        "code": "" if (bool(rep.get("ok")) and bool(v.get("ok"))) else ("verify_failed" if bool(rep.get("ok")) else str(rep.get("code") or "reproduce_failed")),
                        "ok": bool(rep.get("ok")) and bool(v.get("ok")),
                        "manifest_sha256_receipt": str(v.get("receipt_manifest_sha256") or ""),
                        "manifest_sha256_computed": str(v.get("manifest_sha256") or ""),
                        "reason": str(rep.get("reason") or v.get("reason") or ""),
                    },
                )

                if bool(rep.get("ok")) and bool(v.get("ok")):
                    mark_stage(workdir=workdir, order_id=str(order_id), stage="VERIFIED")
                    code, b, ct = _json_bytes({"status": "ok", "reproduce": rep, "verify": v.get("verify")}, 200)
                    return self._send(code, b, ct)

                if not bool(rep.get("ok")):
                    code, b, ct = _json_bytes({"status": "error", "code": str(rep.get("code") or "reproduce_failed"), "reason": str(rep.get("reason") or "")}, 500)
                    return self._send(code, b, ct)

                code, b, ct = _json_bytes({"status": "error", "code": "verify_failed", "reason": str(v.get("reason") or "")}, 403)
                return self._send(code, b, ct)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
                code, b, ct = _json_bytes({"status": "error", "code": "reproduce_failed", "reason": "exception"}, 500)
                return self._send(code, b, ct)

        if path == "/preflight":






            # Public: lets UI detect whether auth is enabled.
            code, b, ct = _json_bytes({
                "status": "ok",
                "auth_enabled": bool(auth_enabled(base_workdir)),
                "host": self.server.server_address[0],
                "port": self.server.server_address[1],
            }, 200)
            return self._send(code, b, ct)

        # Minimal health endpoint (handy for tooling / curl checks).
        # ROI FIX 1: Also write studio/out/health.json (deterministic) for artifact_written evidence.
        if path == "/health":
            health_data = {"status": "ok"}
            # Write to studio/out/health.json (deterministic, sorted keys)
            out_dir = os.path.join(workdir, "out")
            try:
                os.makedirs(out_dir, exist_ok=True)
                health_path = os.path.join(out_dir, "health.json")
                with open(health_path, "w", encoding="utf-8") as f:
                    json.dump(health_data, f, sort_keys=True, ensure_ascii=False, indent=2)
            except (OSError, IOError):
                pass  # Don't fail HTTP response if file write fails
            code, b, ct = _json_bytes(health_data, 200)
            return self._send(code, b, ct)
        
        # ROI FIX 1: /deliverables endpoint (for studio-0020)
        if path == "/deliverables":
            try:
                dels = list_deliverables(workdir)
                code, b, ct = _json_bytes({"status": "ok", "deliverables": dels}, 200)
            except (OSError, ValueError, TypeError) as e:
                code, b, ct = _json_bytes({"status": "error", "error": str(e)}, 500)
            return self._send(code, b, ct)




        # Catalog detail endpoint (read-only): GET /catalog/<template_id>
        # Returns a single template definition plus deterministic metadata for UI deep-links.
        if path.startswith("/catalog/"):
            tid = path[len("/catalog/"):].strip("/")
            try:
                tpls = list_templates()
                # Deterministic lookup: template_ids are stable, list order is deterministic.
                tpl = next((t for t in tpls if str(t.get("template_id") or "") == tid), None)
                if tpl is None:
                    code, b, ct = _json_bytes({"status": "fail", "reason": "unknown_template", "template_id": tid}, 404)
                    return self._send(code, b, ct)
                payload = {
                    "status": "ok",
                    "template": tpl,
                    "meta": {
                        "featured_template_id": str(featured_template_id() or ""),
                        "generator_status": generator_status(tid),
                        "generator_meta": _generator_meta_json(generator_meta(tid)),
                    },
                }
                code, b, ct = _json_bytes(payload, 200)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
                code, b, ct = _json_bytes({"status": "error", "error": str(e), "template_id": tid}, 500)
            return self._send(code, b, ct)
        if path == "/auth/status":
            enabled = bool(auth_enabled(base_workdir))
            has_users = bool(auth_has_any_user(base_workdir))
            invite = read_invite_code(base_workdir) if enabled else None
            invite_required = bool(invite) and has_users
            code, b, ct = _json_bytes(
                {
                    "status": "ok",
                    "auth_enabled": enabled,
                    "has_users": has_users,
                    "invite_required": invite_required,
                },
                200,
            )
            return self._send(code, b, ct)

        if path == "/auth/whoami":
            tok = _bearer_token(self.headers)
            u = verify_token(base_workdir, tok) if auth_enabled(base_workdir) else None
            code, b, ct = _json_bytes({
                "status": "ok",
                "auth_enabled": bool(auth_enabled(base_workdir)),
                "user_id": u.user_id if u else None,
                "roles": list(u.roles) if u else [],
            }, 200)
            return self._send(code, b, ct)

        if path == "/auth/users":
            # Admin-only.
            if not auth_enabled(base_workdir):
                code, b, ct = _json_bytes({"status":"fail","reason":"auth_not_enabled"}, 400)
                return self._send(code, b, ct)
            tok = _bearer_token(self.headers)
            u = verify_token(base_workdir, tok)
            if not _is_admin(u):
                code, b, ct = _json_bytes({"error":"forbidden"}, 403)
                return self._send(code, b, ct)
            from studio.auth import _load_users  # internal helper (file-based)
            users = _load_users(base_workdir)
            safe = {}
            for uid, rec in (users or {}).items():
                if not isinstance(rec, dict):
                    continue
                safe[uid] = {
                    "roles": list(rec.get("roles") or ["user"]),
                    "disabled": bool(rec.get("disabled")),
                }
            code, b, ct = _json_bytes({"status":"ok","users": safe}, 200)
            return self._send(code, b, ct)

        # Referral code for authenticated user.
        # GET /auth/referral  → {ok, code, referrals_count, rewards_granted, referred_users}
        if path == "/auth/referral":
            if not auth_enabled(base_workdir):
                code, b, ct = _json_bytes({"status": "fail", "reason": "auth_not_enabled"}, 400)
                return self._send(code, b, ct)
            tok = _bearer_token(self.headers)
            u = verify_token(base_workdir, tok)
            if u is None:
                code, b, ct = _json_bytes({"error": "unauthorized"}, 401)
                return self._send(code, b, ct)
            try:
                from studio.referral_v1 import get_referral_stats
                stats = get_referral_stats(base_workdir, u.user_id)
                code, b, ct = _json_bytes({"status": "ok", **stats}, 200)
            except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError) as e:
                code, b, ct = _json_bytes({"status": "error", "error": str(e)}, 500)
            return self._send(code, b, ct)

        # Health (used by aurion_web/status)
        if path == "/api/health":
            code, b, ct = _json_bytes({
                "status": "ok",
                "service": "studio",
                "schema": "studio_health_v1",
            }, 200)
            return self._send(code, b, ct)
        # UI routes
        if path in ("/", "/ui", "/ui/"):
            ui_path = os.path.join(self.server.ui_root, "index.html")
            code, b, ct = _file_bytes(ui_path, 200)
            return self._send(code, b, ct)

        if path.startswith("/ui/"):
            rel = path[len("/ui/"):].replace("\\","/")
            if ".." in rel.split("/"):
                code, b, ct = _json_bytes({"error":"forbidden"}, 403)
                return self._send(code, b, ct)
            fp = os.path.join(self.server.ui_root, rel)
            if os.path.isfile(fp):
                code, b, ct = _file_bytes(fp, 200)
                return self._send(code, b, ct)

        # Products (pricing truth)
        if path == "/products":
            try:
                # Repo-root catalog file; stable and deterministic.
                repo_root = Path(__file__).resolve().parents[1]
                fp = repo_root / "studio" / "catalog_v1.json"
                payload = json.loads(fp.read_text(encoding="utf-8"))
                code, b, ct = _json_bytes({"status":"ok", "schema":"studio_products_v1", "products": payload.get("products") or []}, 200)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
                code, b, ct = _json_bytes({"status":"error", "error": str(e)}, 500)
            return self._send(code, b, ct)

        # Catalog (compat: also serves as /templates/status payload shape)
        if path in ("/catalog", "/templates/status"):
            tpls = []
            # Deterministic ordering: template_id ascending (stable across OS/filesystems).
            for t in sorted(list_templates(), key=lambda _t: str(_t.get("template_id") or "")):
                tid = t.get("template_id")
                meta = _generator_meta_json(generator_meta(tid))
                rec = dict(t)
                rec["template_status"] = "OK"  # template exists in catalog
                rec["generator_status"] = generator_status(tid)
                rec["scaffold_only"] = bool(meta.get("scaffold_only", True)) if meta else True
                rec["generator_note"] = str(meta.get("note") or "No generator registered.") if meta else "No generator registered."
                tpls.append(rec)
            code, b, ct = _json_bytes({"status": "ok", "templates": tpls, "featured_template_id": featured_template_id()}, 200)
            return self._send(code, b, ct)

        # API routes
        p = path.rstrip("/")
        parts = [x for x in p.split("/") if x]

        try:
            if parts == ["orders"]:
                code, b, ct = _json_bytes(list_orders(workdir))

            elif len(parts) == 2 and parts[0] == "orders":
                order_id = unquote(parts[1])
                order_path = os.path.join(workdir, "orders", f"{order_id}.json")
                order_obj = {"order_id": order_id}
                if os.path.isfile(order_path):
                    try:
                        with open(order_path, "r", encoding="utf-8") as f:
                            order_obj = json.load(f)
                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
                        order_obj = {"order_id": order_id, "error": "unreadable_order_json"}

                stage = ""
                if isinstance(order_obj, dict):
                    v_stage = order_obj.get("stage")
                    v_status = order_obj.get("status")
                    if isinstance(v_stage, str):
                        stage = v_stage
                    elif isinstance(v_status, str):
                        stage = v_status
                if not stage:
                    stage = "NEW"


                latest_demo = latest_run(workdir, order_id, stage="DEMO_READY")
                latest_full = latest_run(workdir, order_id, stage="FULL_READY")

                # v174: attach deliverable evidence (exports/manifest.json) for trust/receipt
                deliverables = []
                try:
                    deliverables = list_deliverables(workdir)
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
                    deliverables = []

                latest_del_demo = None
                latest_del_full = None
                for d in deliverables:
                    if not isinstance(d, dict):
                        continue
                    if d.get("order_id") != order_id:
                        continue
                    st = d.get("stage")
                    if st == "DEMO_READY":
                        latest_del_demo = d
                    elif st == "FULL_READY":
                        latest_del_full = d

                manifest_sha256 = ""
                manifest_path = os.path.join(workdir, "exports", "manifest.json")
                if os.path.isfile(manifest_path):
                    try:
                        with open(manifest_path, "rb") as f:
                            manifest_sha256 = hashlib.sha256(f.read()).hexdigest()
                    except OSError:
                        manifest_sha256 = ""

                # v540: attach entitlement + payment marker info for UI (reason codes / trust proof).
                ent_rec = _entitlement_for(workdir=workdir, order_id=order_id)
                ent_full = _check_entitlement_for_stage(workdir=workdir, order_id=order_id, stage="FULL_READY")

                pay_path = os.path.join(workdir, "payments", f"{order_id}.json")
                pay_marker = {"present": False, "status": "", "schema": "", "path": f"payments/{order_id}.json"}
                if os.path.isfile(pay_path):
                    pay_marker["present"] = True
                    try:
                        pobj = json.loads(Path(pay_path).read_text(encoding="utf-8"))
                        if isinstance(pobj, dict):
                            pay_marker["status"] = str(pobj.get("status") or "")
                            pay_marker["schema"] = str(pobj.get("schema") or "")
                    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
                        pay_marker["status"] = "unreadable"

                code, b, ct = _json_bytes({
                    "status": "ok",
                    "order": order_obj if isinstance(order_obj, dict) else {"order_id": order_id},
                    "derived": {
                        "stage": stage,
                        "has_demo": bool(latest_demo is not None),
                        "has_full": bool(latest_full is not None),
                        "manifest_sha256": manifest_sha256,
                        "latest_deliverable_demo": latest_del_demo,
                        "latest_deliverable_full": latest_del_full,
                        "entitlement": ent_rec,
                        "entitlement_full_check": ent_full,
                        "payment_marker": pay_marker,
                    },
                })

            elif len(parts) == 3 and parts[0] == "orders" and parts[2] == "runs":
                order_id = unquote(parts[1])
                code, b, ct = _json_bytes(list_runs(workdir, order_id))

            elif len(parts) == 3 and parts[0] == "orders" and parts[2] == "advance":
                order_id = unquote(parts[1])
                auto = qs.get("auto_payment", ["0"])[0] in ("1","true","yes")
                code, b, ct = _json_bytes(advance(workdir, order_id, auto_payment=auto))

            elif len(parts) == 3 and parts[0] == "orders" and parts[2] == "advance_to_full":
                order_id = unquote(parts[1])
                auto = qs.get("auto_payment", ["1"])[0] in ("1","true","yes")
                code, b, ct = _json_bytes(advance_to_full(workdir, order_id, auto_payment=auto))

            
            elif parts == ["deliverables"]:
                code, b, ct = _json_bytes(list_deliverables(workdir))

            elif len(parts) == 3 and parts[0] == "deliverables" and parts[2] == "download":
                did = unquote(parts[1])
                rec = find_deliverable(workdir, did)
                if rec is None:
                    code, b, ct = _json_bytes({"error":"not found"}, 404)
                else:
                    # v221: Server-side verify gate (do NOT rely on UI).
                    v = _studio_verify_latest_obj(workdir=workdir)
                    ctr = _next_studio_trust_audit_counter(workdir=workdir)
                    _append_studio_trust_audit_jsonl(
                        workdir=workdir,
                        rec={
                            "schema": "studio_trust_audit_v1",
                            "seq": int(ctr),
                            "action": "download_latest",
                            "ok": bool(v.get("ok")),
                            "manifest_sha256_receipt": str(v.get("receipt_manifest_sha256") or ""),
                            "manifest_sha256_computed": str(v.get("manifest_sha256") or ""),
                            "reason": str(v.get("reason") or ""),
                        },
                    )
                    if not bool(v.get("ok")):
                        code, b, ct = _json_bytes(
                            {"status": "error", "code": "verify_failed", "reason": str(v.get("reason") or "")},
                            403,
                        )
                        return self._send(code, b, ct)
                    out_zip = os.path.join(workdir, rec["zip"])
                    with open(out_zip, "rb") as fz:
                        zb = fz.read()
                    fname = os.path.basename(out_zip)
                    return self._send(200, zb, "application/zip", extra_headers={
                        "Content-Disposition": f'attachment; filename="{fname}"'
                    })
            elif len(parts) == 3 and parts[0] == "orders" and parts[2] in ("export", "download"):
                order_id = unquote(parts[1])
                stage = qs.get("stage", [None])[0]
                latest_flag = qs.get("latest", ["1"])[0] in ("1","true","yes")
                out = qs.get("out", [None])[0]
                if out is None:
                    out = f"exports/{order_id}_{stage or 'latest'}.zip"
                out = out.replace("\\","/")
                if not _is_safe_relpath(out):
                    code, b, ct = _json_bytes({"error":"unsafe out path"}, 400)
                    return self._send(code, b, ct)

                out_zip = os.path.join(workdir, out)
                os.makedirs(os.path.dirname(out_zip), exist_ok=True)

                if latest_flag:
                    r = latest_run(workdir, order_id, stage=stage)
                    if r is None:
                        code, b, ct = _json_bytes({"error":"no runs found"}, 404)
                    else:
                        # v222: Payment/entitlement gate for export/download.
                        st = str(r.get("stage") or "")
                        ent = _check_entitlement_for_stage(workdir=workdir, order_id=order_id, stage=st)
                        if not bool(ent.get("ok")):
                            ctr = _next_studio_trust_audit_counter(workdir=workdir)
                            _append_studio_trust_audit_jsonl(
                                workdir=workdir,
                                rec={
                                    "schema": "studio_trust_audit_v1",
                                    "seq": int(ctr),
                                    "action": "download_latest",
                                    "order_id": str(order_id),
                                    "stage": st,
                                    "paid": bool(ent.get("paid") is True),
                                    "code": str(ent.get("code") or "payment_required"),
                                    "ok": False,
                                    "manifest_sha256_receipt": "",
                                    "manifest_sha256_computed": "",
                                    "reason": str(ent.get("reason") or ""),
                                },
                            )
                            code, b, ct = _json_bytes(
                                {"status": "error", "code": "payment_required", "reason": str(ent.get("reason") or "")},
                                402,
                            )
                            return self._send(code, b, ct)

                        # Export creates the bundle + exports/manifest.json. Only after that do we
                        # materialize the runtime deliverable and enforce the server-side verify gate.
                        if os.path.isfile(out_zip):
                            _hb = Path(out_zip).read_bytes()
                            h = hashlib.sha256(_hb).hexdigest()
                        else:
                            h = export_run_bundle(workdir, order_id, r["stage"], r["run_id"], out_zip)
                        # Order lifecycle V1 (runtime truth): a deterministic bundle exists.
                        mark_stage(workdir=workdir, order_id=str(order_id), stage="BUILT")
                        # Ensure runtime trust files exist, but NEVER rewrite existing trust surface.
                        # Only bootstrap missing pieces, deterministically.
                        try:
                            demo_dir = os.path.join(workdir, "studio", "out", "demo")
                            manifest_path = os.path.join(demo_dir, "manifest.json")
                            receipt_path = os.path.join(demo_dir, "receipt.json")

                            if not os.path.isfile(manifest_path):
                                # Missing manifest => safe to bootstrap full trust files using the
                                # Product Contract V1 compatible schema (studio_manifest_v1).
                                from studio.deliverable_trust_files import ensure_demo_deliverable_trust_files

                                ensure_demo_deliverable_trust_files(
                                    workdir=workdir,
                                    order_id=str(order_id),
                                    stage=str(st),
                                    key_files=None,
                                )
                            elif not os.path.isfile(receipt_path):
                                # Missing receipt only => write receipt binding to the existing manifest bytes,
                                # without rewriting the manifest (no tamper masking).
                                import json as _json

                                m_obj = _json.loads(Path(manifest_path).read_text(encoding="utf-8"))
                                m_bytes = _canonical_dumps(m_obj).encode("utf-8")
                                m_sha = hashlib.sha256(m_bytes).hexdigest()
                                os.makedirs(demo_dir, exist_ok=True)
                                Path(receipt_path).write_text(
                                    _canonical_dumps(
                                        {
                                            "schema": "studio_receipt_v1",
                                            "order_id": str(order_id),
                                            "stage": str(st),
                                            "manifest_sha256": str(m_sha),
                                        }
                                    ),
                                    encoding="utf-8",
                                )
                        except (OSError, ValueError, TypeError, ImportError, json.JSONDecodeError):
                            pass

                        # v221: Server-side verify gate (export + download).
                        v = _studio_verify_latest_obj(workdir=workdir)
                        ctr = _next_studio_trust_audit_counter(workdir=workdir)
                        _append_studio_trust_audit_jsonl(
                            workdir=workdir,
                            rec={
                                "schema": "studio_trust_audit_v1",
                                "seq": int(ctr),
                                "action": "export_latest" if parts[2] == "export" else "download_latest",
                                "order_id": str(order_id),
                                "stage": st,
                                "paid": bool(ent.get("paid") is True),
                                "code": "" if bool(v.get("ok")) else "verify_failed",
                                "ok": bool(v.get("ok")),
                                "manifest_sha256_receipt": str(v.get("receipt_manifest_sha256") or ""),
                                "manifest_sha256_computed": str(v.get("manifest_sha256") or ""),
                                "reason": "" if bool(v.get("ok")) else str(v.get("reason") or ""),
                            },
                        )
                        if not bool(v.get("ok")):
                            code, b, ct = _json_bytes(
                                {"status": "error", "code": "verify_failed", "reason": str(v.get("reason") or "")},
                                403,
                            )
                            return self._send(code, b, ct)

                        # Order lifecycle V1 (runtime truth): trust gate passed.
                        mark_stage(workdir=workdir, order_id=str(order_id), stage="VERIFIED")

                        if parts[2] == "export":
                            # v236: deterministic export metadata surface (no side effects).
                            demo_dir = os.path.join(workdir, "studio", "out", "demo")
                            manifest_path = os.path.join(demo_dir, "manifest.json")
                            receipt_path = os.path.join(demo_dir, "receipt.json")
                            manifest_bytes = Path(manifest_path).read_bytes() if os.path.isfile(manifest_path) else b""
                            receipt_bytes = Path(receipt_path).read_bytes() if os.path.isfile(receipt_path) else b""
                            manifest_sha256 = hashlib.sha256(manifest_bytes).hexdigest() if manifest_bytes else ""
                            receipt_sha256 = hashlib.sha256(receipt_bytes).hexdigest() if receipt_bytes else ""

                            _inputs_obj = {
                                "order_id": str(order_id),
                                "stage": str(r["stage"]),
                                "run_id": str(r["run_id"]),
                                "bundle_sha256": str(h),
                                "manifest_sha256": str(manifest_sha256),
                                "receipt_sha256": str(receipt_sha256),
                            }
                            inputs_hash = hashlib.sha256(_canonical_dumps(_inputs_obj).encode("utf-8")).hexdigest()

                            code, b, ct = _json_bytes(
                                {
                                    "schema": "studio_order_export_response_v1",
                                    "schema_version": 1,
                                    "order_id": str(order_id),
                                    "stage": str(r["stage"]),
                                    "run_id": str(r["run_id"]),
                                    "zip": str(out),
                                    "sha256": str(h),
                                    "bundle_sha256": str(h),
                                    "manifest_sha256": str(manifest_sha256),
                                    "receipt_sha256": str(receipt_sha256),
                                    "inputs_hash": str(inputs_hash),
                                    "generated_by": "studio/http_api.py",
                                }
                            )
                        else:
                            # download zip bytes
                            # Order lifecycle V1 (runtime truth): user received the deliverable bytes.
                            mark_stage(workdir=workdir, order_id=str(order_id), stage="DOWNLOADED")
                            with open(out_zip, "rb") as f:
                                zb = f.read()
                            fname = os.path.basename(out)
                            return self._send(200, zb, "application/zip", extra_headers={
                                "Content-Disposition": f'attachment; filename="{fname}"'
                            })
                else:
                    run_id = qs.get("run_id", [None])[0]
                    if stage is None or run_id is None:
                        code, b, ct = _json_bytes({"error":"stage and run_id required when latest=0"}, 400)
                    else:
                        # v222: Payment/entitlement gate for explicit stage.
                        ent = _check_entitlement_for_stage(workdir=workdir, order_id=order_id, stage=str(stage))
                        if not bool(ent.get("ok")):
                            ctr = _next_studio_trust_audit_counter(workdir=workdir)
                            _append_studio_trust_audit_jsonl(
                                workdir=workdir,
                                rec={
                                    "schema": "studio_trust_audit_v1",
                                    "seq": int(ctr),
                                    "action": "download_latest",
                                    "order_id": str(order_id),
                                    "stage": str(stage),
                                    "paid": bool(ent.get("paid") is True),
                                    "code": str(ent.get("code") or "payment_required"),
                                    "ok": False,
                                    "manifest_sha256_receipt": "",
                                    "manifest_sha256_computed": "",
                                    "reason": str(ent.get("reason") or ""),
                                },
                            )
                            code, b, ct = _json_bytes(
                                {"status": "error", "code": "payment_required", "reason": str(ent.get("reason") or "")},
                                402,
                            )
                            return self._send(code, b, ct)

                        ctr = _next_studio_trust_audit_counter(workdir=workdir)
                        _append_studio_trust_audit_jsonl(
                            workdir=workdir,
                            rec={
                                "schema": "studio_trust_audit_v1",
                                "seq": int(ctr),
                                "action": "download_latest",
                                "order_id": str(order_id),
                                "stage": str(stage),
                                "paid": bool(ent.get("paid") is True),
                                "code": "",
                                "ok": True,
                                "manifest_sha256_receipt": "",
                                "manifest_sha256_computed": "",
                                "reason": "",
                            },
                        )
                        if os.path.isfile(out_zip):
                            _hb = Path(out_zip).read_bytes()
                            h = hashlib.sha256(_hb).hexdigest()
                        else:
                            h = export_run_bundle(workdir, order_id, stage, run_id, out_zip)
                        # Order lifecycle V1 (runtime truth): a deterministic bundle exists.
                        mark_stage(workdir=workdir, order_id=str(order_id), stage="BUILT")
                        # Ensure runtime trust files exist, but NEVER rewrite existing trust surface.
                        # Only bootstrap missing pieces, deterministically.
                        try:
                            demo_dir = os.path.join(workdir, "studio", "out", "demo")
                            manifest_path = os.path.join(demo_dir, "manifest.json")
                            receipt_path = os.path.join(demo_dir, "receipt.json")

                            if not os.path.isfile(manifest_path):
                                from studio.deliverable_trust_files import ensure_demo_deliverable_trust_files

                                ensure_demo_deliverable_trust_files(
                                    workdir=workdir,
                                    order_id=str(order_id),
                                    stage=str(stage),
                                    key_files=None,
                                )
                            elif not os.path.isfile(receipt_path):
                                import json as _json

                                m_obj = _json.loads(Path(manifest_path).read_text(encoding="utf-8"))
                                m_bytes = _canonical_dumps(m_obj).encode("utf-8")
                                m_sha = hashlib.sha256(m_bytes).hexdigest()
                                os.makedirs(demo_dir, exist_ok=True)
                                Path(receipt_path).write_text(
                                    _canonical_dumps(
                                        {
                                            "schema": "studio_receipt_v1",
                                            "order_id": str(order_id),
                                            "stage": str(stage),
                                            "manifest_sha256": str(m_sha),
                                        }
                                    ),
                                    encoding="utf-8",
                                )
                        except (OSError, ValueError, TypeError, ImportError, json.JSONDecodeError):
                            pass

                        v = _studio_verify_latest_obj(workdir=workdir)
                        ctr = _next_studio_trust_audit_counter(workdir=workdir)
                        _append_studio_trust_audit_jsonl(
                            workdir=workdir,
                            rec={
                                "schema": "studio_trust_audit_v1",
                                "seq": int(ctr),
                                "action": "export_latest" if parts[2] == "export" else "download_latest",
                                "order_id": str(order_id),
                                "stage": str(stage),
                                "paid": bool(ent.get("paid") is True),
                                "code": "" if bool(v.get("ok")) else "verify_failed",
                                "ok": bool(v.get("ok")),
                                "manifest_sha256_receipt": str(v.get("receipt_manifest_sha256") or ""),
                                "manifest_sha256_computed": str(v.get("manifest_sha256") or ""),
                                "reason": "" if bool(v.get("ok")) else str(v.get("reason") or ""),
                            },
                        )
                        if not bool(v.get("ok")):
                            code, b, ct = _json_bytes(
                                {"status": "error", "code": "verify_failed", "reason": str(v.get("reason") or "")},
                                403,
                            )
                            return self._send(code, b, ct)

                        # Order lifecycle V1 (runtime truth): trust gate passed.
                        mark_stage(workdir=workdir, order_id=str(order_id), stage="VERIFIED")

                        if parts[2] == "export":
                            # v236: deterministic export metadata surface (no side effects).
                            demo_dir = os.path.join(workdir, "studio", "out", "demo")
                            manifest_path = os.path.join(demo_dir, "manifest.json")
                            receipt_path = os.path.join(demo_dir, "receipt.json")
                            manifest_bytes = Path(manifest_path).read_bytes() if os.path.isfile(manifest_path) else b""
                            receipt_bytes = Path(receipt_path).read_bytes() if os.path.isfile(receipt_path) else b""
                            manifest_sha256 = hashlib.sha256(manifest_bytes).hexdigest() if manifest_bytes else ""
                            receipt_sha256 = hashlib.sha256(receipt_bytes).hexdigest() if receipt_bytes else ""

                            _inputs_obj = {
                                "order_id": str(order_id),
                                "stage": str(stage),
                                "run_id": str(run_id),
                                "bundle_sha256": str(h),
                                "manifest_sha256": str(manifest_sha256),
                                "receipt_sha256": str(receipt_sha256),
                            }
                            inputs_hash = hashlib.sha256(_canonical_dumps(_inputs_obj).encode("utf-8")).hexdigest()

                            code, b, ct = _json_bytes(
                                {
                                    "schema": "studio_order_export_response_v1",
                                    "schema_version": 1,
                                    "order_id": str(order_id),
                                    "stage": str(stage),
                                    "run_id": str(run_id),
                                    "zip": str(out),
                                    "sha256": str(h),
                                    "bundle_sha256": str(h),
                                    "manifest_sha256": str(manifest_sha256),
                                    "receipt_sha256": str(receipt_sha256),
                                    "inputs_hash": str(inputs_hash),
                                    "generated_by": "studio/http_api.py",
                                }
                            )
                        else:
                            # Order lifecycle V1 (runtime truth): user received the deliverable bytes.
                            mark_stage(workdir=workdir, order_id=str(order_id), stage="DOWNLOADED")
                            with open(out_zip, "rb") as f:
                                zb = f.read()
                            fname = os.path.basename(out)
                            return self._send(200, zb, "application/zip", extra_headers={
                                "Content-Disposition": f'attachment; filename="{fname}"'
                            })

            else:
                code, b, ct = _json_bytes({"error":"not found"}, 404)

        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
            code, b, ct = _json_bytes({"error":str(e)}, 500)

        return self._send(code, b, ct)

    def _read_json_body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        # Be tolerant: some clients may include a BOM.
        txt = raw.decode("utf-8-sig", errors="strict")
        return json.loads(txt)

    def do_POST(self):
        """Minimal write endpoints.

        POST /intake
          body: {order_id?, template_id, options?, customer_id?, run_e2e?}

        POST /backlog/run
          body: {limit?}

        Notes:
        - Determinism: ordering + JSON serialization is stable; run IDs are derived.
        - Security: this is a local dev API (no auth, no sandboxing).
        """

        try:
            base_workdir = self.server.workdir
            path = self.path.split("?")[0]
            parts = path.strip("/").split("/") if path.strip("/") else []

            # Self-register (bootstrap): allowed only when auth is enabled.
            # A1.1: studio.auth.register_user is the single authority for the
            # bootstrap-admin rule and invite enforcement — the HTTP layer only
            # maps its stable ValueError codes to status codes and never
            # duplicates role policy here.
            if parts == ["auth", "register"]:
                body = self._read_json_body()
                user_id = body.get("user_id")
                password = body.get("password")
                invite_code = body.get("invite_code")
                if not auth_enabled(base_workdir):
                    code, b, ct = _json_bytes({"status": "fail", "reason": "auth_not_enabled"}, 400)
                    return self._send(code, b, ct)
                if not user_id or not password:
                    code, b, ct = _json_bytes({"status": "fail", "reason": "missing_credentials"}, 400)
                    return self._send(code, b, ct)
                try:
                    rec = register_user(
                        base_workdir,
                        str(user_id),
                        str(password),
                        None if invite_code is None else str(invite_code),
                    )
                except ValueError as e:
                    reason = str(e)  # stable reason codes from studio.auth, not exception prose
                    http_status = 403 if reason == "invalid_invite_code" else 400
                    code, b, ct = _json_bytes({"status": "fail", "reason": reason}, http_status)
                    return self._send(code, b, ct)
                tok = str(rec.get("token") or "")
                user_view = {
                    "user_id": rec.get("user_id"),
                    "roles": rec.get("roles"),
                    "disabled": rec.get("disabled"),
                }
                code, b, ct = _json_bytes({"status": "ok", "token": tok, "user": user_view}, 200)
                return self._send(code, b, ct)

            # Auth login is public (when auth enabled).
            if parts == ["auth", "login"]:
                body = self._read_json_body()
                user_id = body.get("user_id")
                password = body.get("password")
                if not auth_enabled(base_workdir):
                    code, b, ct = _json_bytes({"status":"fail","reason":"auth_not_enabled"}, 400)
                    return self._send(code, b, ct)
                if not user_id or not password:
                    code, b, ct = _json_bytes({"status":"fail","reason":"missing_credentials"}, 400)
                    return self._send(code, b, ct)
                from studio.auth import login
                tok = login(base_workdir, str(user_id), str(password))
                if not tok:
                    code, b, ct = _json_bytes({"status":"fail","reason":"invalid_credentials"}, 401)
                    return self._send(code, b, ct)
                code, b, ct = _json_bytes({"status":"ok","token": tok, "user_id": str(user_id)}, 200)
                return self._send(code, b, ct)

            # Admin-only: create/update users.
            if parts == ["auth", "users"]:
                if not auth_enabled(base_workdir):
                    code, b, ct = _json_bytes({"status":"fail","reason":"auth_not_enabled"}, 400)
                    return self._send(code, b, ct)
                tok = _bearer_token(self.headers)
                u = verify_token(base_workdir, tok)
                if not _is_admin(u):
                    code, b, ct = _json_bytes({"error":"forbidden"}, 403)
                    return self._send(code, b, ct)
                body = self._read_json_body()
                from studio.auth import create_user
                user_id = body.get("user_id")
                password = body.get("password")
                roles = body.get("roles") or ["user"]
                disabled = bool(body.get("disabled"))
                if not user_id or not password:
                    code, b, ct = _json_bytes({"status":"fail","reason":"missing_user_or_password"}, 400)
                    return self._send(code, b, ct)
                rec = create_user(base_workdir, str(user_id), str(password), roles=list(roles), disabled=disabled)
                code, b, ct = _json_bytes({"status":"ok","user": rec}, 200)
                return self._send(code, b, ct)

            # Enforce auth for all other write endpoints when enabled.
            user = None
            if auth_enabled(base_workdir):
                tok = _bearer_token(self.headers)
                user = verify_token(base_workdir, tok)
                if user is None:
                    code, b, ct = _json_bytes({"error":"unauthorized"}, 401)
                    return self._send(code, b, ct)

            workdir = resolve_user_workdir(base_workdir, user.user_id) if user else base_workdir

            # Operator queue (A2): delegated approval over the customer's
            # workdir (base workdir + verified registry, never the admin's own).
            if len(parts) >= 2 and parts[0] == "agent" and parts[1] == "operator":
                # A2.1: untrusted browser origins are rejected up-front —
                # before owner resolution, order reads or any write — with a
                # stable code that leaks nothing about owners/orders.
                if not self._origin_trusted():
                    code, b, ct = _json_bytes({"status": "error", "code": "forbidden_origin"}, 403)
                    return self._send(code, b, ct)
                from studio.agent_service_api_v1 import route_operator_post
                try:
                    operator_body = self._read_json_body()
                except (OSError, ValueError, TypeError, UnicodeDecodeError, json.JSONDecodeError):
                    code, b, ct = _json_bytes({"status": "error", "code": "invalid_body"}, 400)
                    return self._send(code, b, ct)
                try:
                    r = route_operator_post(
                        base_workdir,
                        path,
                        auth_on=auth_enabled(base_workdir),
                        is_admin=_is_admin(user),
                        approver=(user.user_id if user else "local_operator"),
                        body=operator_body,
                    )
                except (OSError, ValueError, TypeError, KeyError, RuntimeError, json.JSONDecodeError, UnicodeDecodeError):
                    # Customer-safe: stable code only, never exception text.
                    code, b, ct = _json_bytes({"status": "error", "code": "internal_error"}, 500)
                    return self._send(code, b, ct)
                if r is not None:
                    code, b, ct, extra = r
                    return self._send(code, b, ct, extra_headers=extra)

            # Agent service (AGENT_SERVICE_MVP): run + human approval endpoints.
            if parts and parts[0] == "agent":
                # Automation dispatch is a state-changing browser action: reject
                # untrusted origins up-front (same CSRF boundary as operator
                # routes), before any read or write.
                if len(parts) == 4 and parts[1] == "orders" and parts[3] == "dispatch" \
                        and not self._origin_trusted():
                    code, b, ct = _json_bytes({"status": "error", "code": "forbidden_origin"}, 403)
                    return self._send(code, b, ct)
                from studio.agent_service_api_v1 import route_agent_post
                try:
                    agent_body = self._read_json_body()
                except (OSError, ValueError, TypeError, UnicodeDecodeError, json.JSONDecodeError):
                    code, b, ct = _json_bytes({"status": "error", "code": "invalid_body"}, 400)
                    return self._send(code, b, ct)
                try:
                    r = route_agent_post(
                        workdir,
                        path,
                        agent_body,
                        auth_on=auth_enabled(base_workdir),
                        is_admin=_is_admin(user),
                        approver=(user.user_id if user else "local_operator"),
                    )
                except (OSError, ValueError, TypeError, KeyError, RuntimeError, json.JSONDecodeError, UnicodeDecodeError):
                    # Customer-safe: stable code only, never exception text.
                    code, b, ct = _json_bytes({"status": "error", "code": "internal_error"}, 500)
                    return self._send(code, b, ct)
                if r is not None:
                    code, b, ct, extra = r
                    return self._send(code, b, ct, extra_headers=extra)

            if parts == ["intake"] or parts == ["studio", "order", "create"] or parts == ["studio", "orders", "create"]:
                body = self._read_json_body()

                # Accept either template_id (legacy) or product_id (catalog order).
                template_id = body.get("template_id")
                product_id = body.get("product_id")
                product = None
                if (template_id is None or str(template_id).strip() == "") and product_id is not None and str(product_id).strip() != "":
                    # Map product → template (first allowed template)
                    try:
                        from studio.catalog_v1 import load_product_catalog_v1

                        cat = load_product_catalog_v1()
                        product = next((p for p in cat["products"] if p.get("id") == str(product_id)), None)
                    except (OSError, ValueError, TypeError, RuntimeError):
                        product = None

                    if product is None:
                        code, b, ct = _json_bytes({"status": "fail", "reason": "unknown_product", "product_id": product_id}, 400)
                        return self._send(code, b, ct)

                    allowed = list(product.get("allowed_templates") or [])
                    template_id = allowed[0] if allowed else None

                if template_id not in set(template_ids()):
                    code, b, ct = _json_bytes({"status": "fail", "reason": "unknown_template", "template_id": template_id}, 400)
                    return self._send(code, b, ct)

                order_id = body.get("order_id")
                try:
                    options = normalize_options(template_id, body.get("options") or {})
                except ValueError as e:
                    code, b, ct = _json_bytes({"status": "fail", "reason": str(e)}, 400)
                    return self._send(code, b, ct)

                # Order ID is optional in the UI. When missing/empty, derive one deterministically.
                # This matches the UI placeholder: "leave empty for deterministic id".


                # Order ID is optional in the UI. When missing/empty, derive one deterministically.
                # This matches the UI placeholder: "leave empty for deterministic id".
                if order_id is None or str(order_id).strip() == "":
                    uid = user.user_id if user else "anon"
                    order_id = deterministic_order_id(uid, template_id, options)

                # Convenience wrapper: same template for demo & full.
                path = create_order_from_template(workdir, order_id, template_id, options=options, overwrite=True, product_id=product_id)
                # Order lifecycle V1 (runtime truth): CREATED is monotonic.
                mark_stage(workdir=workdir, order_id=str(order_id), stage="CREATED")
                with open(path, "r", encoding="utf-8-sig") as f:
                    order = json.load(f)

                # Optional: materialize a receipt bundle for the created order.
                bundle_rel = ""
                if bool(body.get("make_receipt_bundle")):
                    try:
                        from studio.order_lifecycle import reproduce_latest_deliverable
                        from studio.receipt_bundle_v1 import write_receipt_bundle_zip

                        reproduce_latest_deliverable(workdir=workdir, order_id=str(order_id), seed=0)
                        bundle_rel = os.path.relpath(
                            write_receipt_bundle_zip(workdir=workdir, order_id=str(order_id), out_rel="exports/receipt_bundle.zip"),
                            workdir,
                        ).replace("\\", "/")
                    except (OSError, ValueError, TypeError, RuntimeError) as e:
                        code, b, ct = _json_bytes({"status": "fail", "reason": "receipt_bundle_failed", "detail": str(e)}, 400)
                        return self._send(code, b, ct)

                if body.get("run_e2e"):
                    res = run_e2e(workdir, order_id=order_id, run_dir=None, auto_payment=bool(body.get("auto_payment")))
                    code, b, ct = _json_bytes({"status": "ok", "order_id": order_id, "order": order, "e2e": res, "receipt_bundle": bundle_rel}, 200)
                else:
                    code, b, ct = _json_bytes({"status": "ok", "order_id": order_id, "order": order, "receipt_bundle": bundle_rel}, 200)
                return self._send(code, b, ct)

            if parts == ["pay"]:
                body = self._read_json_body()
                order_id = body.get("order_id")
                if not order_id:
                    code, b, ct = _json_bytes({"status": "fail", "reason": "missing_order_id"}, 400)
                    return self._send(code, b, ct)
                from studio.payments import process_payment
                adapter = body.get("adapter") or "local_marker"
                payload = body.get("payload") or {}
                pres = process_payment(workdir, order_id=order_id, adapter=str(adapter), payload=payload)
                pay_status = str((pres.get("status") if isinstance(pres, dict) else "") or "").upper()
                if pay_status in ("PAID", "OK", "CONFIRMED"):
                    _set_entitlement_paid(workdir=workdir, order_id=str(order_id), paid=True)
                    mark_stage(workdir=workdir, order_id=str(order_id), stage="PAID")
                    amount_usd = float(body.get("amount_usd") or body.get("payload", {}).get("amount_cents", 0) / 100)
                    if amount_usd > 0:
                        emit_err = None
                        try:
                            from studio.revenue_outbox import emit_studio_revenue
                            emit_studio_revenue(workdir, order_id=str(order_id), amount_usd=amount_usd)
                        except (OSError, ValueError, TypeError, ImportError, KeyError, RuntimeError) as e:
                            emit_err = e
                        if emit_err is not None:
                            _ = emit_err
                    if body.get("run_e2e"):
                        res = run_e2e(workdir, order_id=order_id, run_dir=None, auto_payment=False)
                        code, b, ct = _json_bytes({"status": "ok", "order_id": order_id, "payment": pres, "e2e": res}, 200)
                    else:
                        code, b, ct = _json_bytes({"status": "ok", "order_id": order_id, "payment": pres}, 200)
                    return self._send(code, b, ct)
                if pay_status == "REQUIRES_PAYMENT":
                    code, b, ct = _json_bytes(
                        {"status": "ok", "order_id": order_id, "payment": pres, "stage": "PAYMENT_REQUIRED"},
                        200,
                    )
                    return self._send(code, b, ct)
                code, b, ct = _json_bytes({"status": "ok", "order_id": order_id, "payment": pres}, 200)
                return self._send(code, b, ct)

            # Stripe webhook — no auth, verified by signature
            if parts == ["stripe", "webhook"]:
                content_length = int(self.headers.get("Content-Length") or 0)
                payload_bytes = self.rfile.read(content_length) if content_length > 0 else b""
                sig_header = self.headers.get("Stripe-Signature") or ""
                try:
                    from studio.payments.adapters import StripeAdapter
                    result = StripeAdapter.handle_webhook(
                        workdir=base_workdir,
                        payload_bytes=payload_bytes,
                        sig_header=sig_header,
                    )
                    order_id = result.get("order_id")
                    if order_id:
                        # Mark entitlement paid so order advances to FULL
                        _set_entitlement_paid(workdir=base_workdir, order_id=str(order_id), paid=True)
                        mark_stage(workdir=base_workdir, order_id=str(order_id), stage="PAID")
                        # P2E reward pool: contribute on confirmed Stripe payment.
                        # P1.1 layer boundary: emit a StudioRevenueEvent (no Game import).
                        stripe_amount = float(result.get("amount_usd") or 0)
                        if stripe_amount > 0:
                            crypto_emit_err = None
                            try:
                                from studio.revenue_outbox import emit_studio_revenue
                                emit_studio_revenue(base_workdir, order_id=str(order_id), amount_usd=stripe_amount)
                            except (OSError, ValueError, TypeError, ImportError, KeyError, RuntimeError) as e:
                                crypto_emit_err = e
                            if crypto_emit_err is not None:
                                _ = crypto_emit_err  # non-fatal
                    code, b, ct = _json_bytes({"status": "ok", "result": result}, 200)
                except ValueError as exc:
                    code, b, ct = _json_bytes({"status": "fail", "reason": str(exc)}, 400)
                except (OSError, TypeError, ImportError, KeyError, RuntimeError, AttributeError) as exc:
                    code, b, ct = _json_bytes({"status": "fail", "reason": str(exc)}, 400)
                return self._send(code, b, ct)

            if parts == ["backlog", "run"]:
                body = self._read_json_body()
                limit = body.get("limit")
                res = process_backlog(workdir, limit=limit, auto_payment=bool(body.get("auto_payment")))
                code, b, ct = _json_bytes({"status": "ok", "results": res}, 200)
                return self._send(code, b, ct)

            # Crypto on-chain payment notification.
            # POST /crypto/payment_notify  body: {order_id, tx_hash}
            if parts == ["crypto", "payment_notify"]:
                body = self._read_json_body()
                order_id = str(body.get("order_id") or "").strip()
                tx_hash = str(body.get("tx_hash") or "").strip()
                if not order_id or not tx_hash:
                    code, b, ct = _json_bytes({"status": "fail", "reason": "missing_order_id_or_tx_hash"}, 400)
                    return self._send(code, b, ct)
                try:
                    from studio.payments.adapters import CryptoPaymentAdapter
                    result = CryptoPaymentAdapter.handle_notify(workdir, order_id, tx_hash)
                    if result.get("ok"):
                        from studio.payments import _mark_paid_entitlement
                        _mark_paid_entitlement(workdir, order_id)
                        mark_stage(workdir=workdir, order_id=order_id, stage="PAID")
                    code, b, ct = _json_bytes({"status": "ok" if result.get("ok") else "fail", **result}, 200)
                except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError) as e:
                    code, b, ct = _json_bytes({"status": "error", "error": str(e)}, 500)
                return self._send(code, b, ct)

            # Referral code redemption (can be called post-registration).
            # POST /auth/referral/redeem  body: {referral_code}
            if parts == ["auth", "referral", "redeem"]:
                body = self._read_json_body()
                referral_code = str(body.get("referral_code") or "").strip()
                if not referral_code:
                    code, b, ct = _json_bytes({"status": "fail", "reason": "missing_referral_code"}, 400)
                    return self._send(code, b, ct)
                uid = user.user_id if user else "anon"
                try:
                    from studio.referral_v1 import redeem_referral_code
                    result = redeem_referral_code(base_workdir, referral_code, uid)
                    code, b, ct = _json_bytes({"status": "ok" if result.get("ok") else "fail", **result}, 200)
                except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError) as e:
                    code, b, ct = _json_bytes({"status": "error", "error": str(e)}, 500)
                return self._send(code, b, ct)

            code, b, ct = _json_bytes({"status": "fail", "reason": "not_found", "path": self.path}, 404)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
            code, b, ct = _json_bytes({"status": "fail", "reason": str(e)}, 500)
        return self._send(code, b, ct)

    def _send(self, code, b, content_type, extra_headers=None):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(b)))
        origin = self._cors_allowed_origin()
        if origin:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Credentials", "true")
        if extra_headers:
            for k,v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(b)

class _StudioHTTPServer(HTTPServer):
    # Windows SO_REUSEADDR lets a SECOND socket bind an actively listening
    # port and silently steal its traffic (parallel test runs mixed packets
    # across concurrent studio servers) — bind exclusively there; POSIX
    # keeps SO_REUSEADDR for fast restarts.
    allow_reuse_address = (os.name != "nt")

    def server_bind(self):
        if os.name == "nt":
            import socket
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        HTTPServer.server_bind(self)


def create_server(workdir, host="127.0.0.1", port=8080):
    """Build the studio server without blocking. Pass port=0 to let the OS
    assign one (the only race-free way to pick a port under parallel tests);
    the actual bound port is in the returned tuple."""
    httpd = _StudioHTTPServer((host, port), Handler)
    httpd.workdir = workdir
    here = os.path.dirname(__file__)
    httpd.ui_root = os.path.join(here, "ui")
    return httpd, int(httpd.server_address[1])


def serve(workdir, host="127.0.0.1", port=8080):
    httpd, _actual = create_server(workdir, host=host, port=port)
    httpd.serve_forever()
