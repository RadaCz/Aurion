"""Oracle poller that calls OpenAI (OPS scope).

Reads oracle requests from:
  work_root/.aurion/oracle/outbox/*.json

Writes oracle responses to:
  work_root/.aurion/oracle/inbox/*.json

This tool is intentionally separated from backlog_loop_cli so that
`pytest` (and core runtime) never triggers network IO.

Usage:
  python -m aurion.tools.oracle_openai_poll_cli <work_root> --model gpt-5

Requires:
  OPENAI_API_KEY environment variable.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

from aurion.tools.oracle_openai_client import call_openai_oracle, OracleCallResult
from aurion.tools.oracle_context_pull import build_context_reply
from aurion.tools.oracle_loop_guard import (
    decide_oracle_send,
    decide_oracle_accept_patch,
    hash_patch_bundle,
    load_oracle_state,
    record_oracle_send,
    record_oracle_patch_response,
    save_oracle_state,
    _canonical_json_bytes as _guard_canonical_json_bytes,
    _sha256_hex as _guard_sha256_hex,
)


def _read_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, obj: Any) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2), encoding="utf-8")


def _append_oracle_audit(work_root: Path, event: Dict[str, Any]) -> None:
    """Append oracle audit event to work_root/.aurion/oracle/audit.jsonl"""
    audit_path = work_root / ".aurion" / "oracle" / "audit.jsonl"
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(event, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    with audit_path.open("a", encoding="utf-8") as f:
        f.write(line)
        f.write("\n")


def _safe_rename_to_sent(
    *,
    req_path: Path,
    req_obj: Dict[str, Any],
    work_root: Path,
) -> None:
    """Rename request file to a .sent marker deterministically.

    If the target .sent file already exists (or the OS raises FileExistsError),
    we rename to a deterministic duplicate name:
      <original>.sent_dup_<hash8>[_<n>]

    An audit event is emitted for the collision case.
    """
    sent_path = req_path.with_suffix(req_path.suffix + ".sent")

    def _dup_target() -> tuple[Path, str]:
        req_bytes = _guard_canonical_json_bytes(req_obj)
        req_hash8 = _guard_sha256_hex(req_bytes)[:8]
        base = req_path.with_suffix(req_path.suffix + f".sent_dup_{req_hash8}")
        # Deterministic collision handling: append an incrementing suffix.
        if not base.exists():
            return base, req_hash8
        n = 2
        while True:
            cand = req_path.with_suffix(req_path.suffix + f".sent_dup_{req_hash8}_{n}")
            if not cand.exists():
                return cand, req_hash8
            n += 1

    # Pre-check exists to behave consistently across platforms.
    if sent_path.exists():
        dup_path, req_hash8 = _dup_target()
        req_path.rename(dup_path)
        _append_oracle_audit(
            work_root,
            {
                "event_type": "ORACLE_OUTBOX_COLLISION",
                "request_id": req_obj.get("request_id"),
                "original_path": req_path.name,
                "duplicate_path": dup_path.name,
                "hash8": req_hash8,
            },
        )
        return

    try:
        req_path.rename(sent_path)
        return
    except FileExistsError:
        dup_path, req_hash8 = _dup_target()
        req_path.rename(dup_path)
        _append_oracle_audit(
            work_root,
            {
                "event_type": "ORACLE_OUTBOX_COLLISION",
                "request_id": req_obj.get("request_id"),
                "original_path": req_path.name,
                "duplicate_path": dup_path.name,
                "hash8": req_hash8,
            },
        )
        return
def _list_requests(outbox: Path) -> List[Path]:
    if not outbox.exists():
        return []
    reqs = [p for p in outbox.glob("req_*.json") if p.is_file()]
    reqs.sort(key=lambda p: p.name)
    return reqs


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("work_root", help="Work root directory used by backlog loop")
    ap.add_argument("--model", default="gpt-5", help="OpenAI model id (Responses API)")
    ap.add_argument("--max", type=int, default=1, help="Max number of requests to process")
    ap.add_argument("--max-attempts", type=int, default=3, help="Max oracle attempts per request_id and baseline_diff_hash")
    ap.add_argument(
        "--max-same-bundle",
        type=int,
        default=2,
        help="Max times the same patch_bundle hash may be returned for the same baseline_diff before blocking",
    )
    ap.add_argument("--timeout-seconds", type=int, default=180, help="Request timeout in seconds (1-600)")
    ap.add_argument("--max-timeouts-per-request", type=int, default=3, help="Max timeouts per request_hash before marking as exhausted")
    ap.add_argument("--dry-run", action="store_true", help="Do not call network; just list queued requests")
    ns = ap.parse_args(argv)

    work_root = Path(ns.work_root)
    oracle_root = work_root / ".aurion" / "oracle"
    outbox = oracle_root / "outbox"
    inbox = oracle_root / "inbox"
    inbox.mkdir(parents=True, exist_ok=True)

    reqs = _list_requests(outbox)
    if not reqs:
        print("NO_OUTBOX")
        return 0

    if ns.dry_run:
        for p in reqs[: ns.max]:
            print(p.name)
        return 0

    state = load_oracle_state(work_root)

    # Repo root = Aurion project root (Aurion_RELEASE_V98_DEBT_FREE)
    repo_root = Path(__file__).resolve().parents[2]

    # Track processed request_ids in this run to avoid duplicates
    processed_request_ids: set[str] = set()

    processed = 0
    for req_path in reqs:
        if processed >= int(ns.max):
            break
        full_req_obj = _read_json(req_path)

        # Handle new structure: {meta: {...}, payload: {...}} or legacy flat structure
        if "meta" in full_req_obj and "payload" in full_req_obj:
            # New structure: extract payload and meta separately
            req_obj = full_req_obj["payload"]
            meta = full_req_obj.get("meta", {})
        else:
            # Legacy structure: treat entire object as payload (backward compatibility)
            req_obj = full_req_obj
            meta = {}

        # Require request_id to be present (backward-compat: check meta if payload doesn't have it)
        request_id = req_obj.get("request_id")
        if not isinstance(request_id, str) or not request_id:
            # Fallback to meta.request_id for backward compatibility
            request_id = meta.get("request_id")
            if isinstance(request_id, str) and request_id:
                # Update payload with request_id (local copy, don't modify original)
                req_obj = dict(req_obj)
                req_obj["request_id"] = request_id
        
        if not isinstance(request_id, str) or not request_id:
            # Skip malformed requests deterministically.
            bad_name = f"{req_path.stem}.bad"
            req_path.rename(req_path.with_name(bad_name))
            continue
        
        # Dedup: skip if request_id already processed in this run
        if request_id in processed_request_ids:
            dedup_run_path = req_path.with_suffix(req_path.suffix + ".dedup_run")
            if not dedup_run_path.exists():
                req_path.rename(dedup_run_path)
            continue
        
        processed_request_ids.add(request_id)

        diff_hash = req_obj.get("baseline_diff_hash")
        if not isinstance(diff_hash, str) or not diff_hash:
            bd = req_obj.get("baseline_diff")
            if isinstance(bd, dict):
                diff_hash = _guard_sha256_hex(_guard_canonical_json_bytes(bd))
            else:
                diff_hash = None

        decision = decide_oracle_send(
            state=state,
            request_id=request_id,
            diff_hash=diff_hash,
            max_attempts=int(ns.max_attempts),
        )
        if not decision.allowed:
            blocked_name = f"{req_path.stem}.blocked"
            req_path.rename(req_path.with_name(blocked_name))
            print(f"BLOCKED {request_id} {decision.reason}")
            continue

        # Get repo_root from meta (new structure) or fallback to inferred
        repo_root_from_meta = None
        if meta and "repo_root" in meta:
            repo_root_from_meta = Path(meta["repo_root"])
        if repo_root_from_meta is None or not repo_root_from_meta.exists():
            repo_root_from_meta = repo_root  # Fallback to inferred

        # ---- Phase A: proposal ----
        # Evidence Reasoner V2 preflight: if evidence is too sparse,
        # request context deterministically and include it in the first oracle call
        # (avoids repeated context rounds).
        preflight_ctx_used = False
        preflight_ctx_req = None
        try:
            from aurion.evidence.reasoner_v2 import evidence_needs_context, build_context_request_for_need_more
            if evidence_needs_context(req_obj):
                preflight_ctx_req = build_context_request_for_need_more(
                    req_obj=req_obj,
                    repo_root=repo_root_from_meta,
                )
        except ImportError:
            preflight_ctx_req = None

        # FIX B: Check for retry marker (empty_patch_bundle retry)
        retry_marker = req_path.with_suffix(req_path.suffix + ".retry_empty_patch")
        is_retry_for_empty = retry_marker.exists()
        if is_retry_for_empty:
            # Remove marker
            try:
                retry_marker.unlink()
            except OSError:
                pass
        
        req_for_oracle = req_obj
        if isinstance(preflight_ctx_req, dict):
            try:
                context_reply = build_context_reply(
                    repo_root=repo_root_from_meta,
                    context_request=preflight_ctx_req,
                    scopes=req_obj.get('contract_scope'),
                    forbidden=req_obj.get('contract_forbidden'),
                    max_total_chars=8000,
                )
            except (ValueError, OSError, UnicodeDecodeError) as e:
                context_reply = None
                preflight_ctx_req = None
            if isinstance(context_reply, dict):
                req_for_oracle = dict(req_obj)
                req_for_oracle['context_round'] = 1
                req_for_oracle['context_request'] = preflight_ctx_req
                req_for_oracle['context_reply'] = context_reply
                preflight_ctx_used = True
                ctx_path = outbox / f'context_reply_{request_id}.json'
                if not ctx_path.exists():
                    _write_json(ctx_path, {
                        'request_id': request_id,
                        'context_request': preflight_ctx_req,
                        'context_reply': context_reply,
                        'source': 'reasoner_v2_preflight',
                    })
        
        # FIX B: Add stronger instruction for empty_patch retry
        if is_retry_for_empty:
            # Add instruction override to request
            req_for_oracle = dict(req_for_oracle) if req_for_oracle is req_obj else req_for_oracle
            req_for_oracle["_oracle_instruction_override"] = (
                "Return JSON with candidates[].patch_bundle.writes[] or deletes[] non-empty. "
                "If you cannot propose a patch, return candidates=[] and include reason='cannot_patch'. "
                "Empty patch_bundle (writes=[] and deletes=[]) is INVALID."
            )

        # TASK 3: Check cache before calling API
        request_bytes = json.dumps(req_for_oracle, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        request_hash = _guard_sha256_hex(request_bytes)
        
        cache_path = work_root / ".aurion" / "oracle" / "cache" / f"{request_hash}.json"
        cache_hit = False
        result = None
        
        if cache_path.exists():
            try:
                cache_data = _read_json(cache_path)
                result = OracleCallResult(
                    request_hash=request_hash,
                    response_hash=cache_data.get("response_hash", ""),
                    raw_response_text=cache_data.get("raw_response_text", ""),
                    parsed=cache_data.get("parsed", {}),
                    error=None,
                )
                cache_hit = True
                _append_oracle_audit(work_root, {
                    "event_type": "ORACLE_CACHE_HIT",
                    "request_id": request_id,
                    "request_hash": request_hash,
                })
            except (OSError, json.JSONDecodeError, ValueError, TypeError, KeyError):
                # Cache corrupted, continue to API call
                pass
        
        # TASK 4: Check timeout budget before calling API
        if not cache_hit:
            timeout_marker_path = work_root / ".aurion" / "oracle" / "timeouts" / f"{request_hash}.json"
            timeout_count = 0
            if timeout_marker_path.exists():
                try:
                    timeout_data = _read_json(timeout_marker_path)
                    timeout_count = int(timeout_data.get("timeouts", 0) or 0)
                except (OSError, json.JSONDecodeError, ValueError, TypeError):
                    pass
            
            if timeout_count >= int(ns.max_timeouts_per_request):
                # TASK 4: Mark as exhausted
                exhausted_path = req_path.with_suffix(req_path.suffix + ".oracle_timeout_exhausted")
                if not exhausted_path.exists():
                    req_path.rename(exhausted_path)
                _append_oracle_audit(work_root, {
                    "event_type": "ORACLE_TIMEOUT_EXHAUSTED",
                    "request_id": request_id,
                    "request_hash": request_hash,
                    "timeouts": timeout_count,
                })
                print(f"EXHAUSTED {request_id} timeout budget exceeded ({timeout_count} timeouts)")
                continue
        
        # Call API if no cache hit
        if not cache_hit:
            result = call_openai_oracle(request_obj=req_for_oracle, model=str(ns.model), timeout_seconds=int(ns.timeout_seconds))
        
        # Handle oracle call errors (timeout, HTTP error, etc.)
        if result.error is not None:
            error = result.error
            # TASK 4: Handle timeout with retry policy (cycle-based backoff)
            if error.error_type in ("TimeoutError", "socket.timeout"):
                timeout_marker_path = work_root / ".aurion" / "oracle" / "timeouts" / f"{result.request_hash}.json"
                timeout_marker_path.parent.mkdir(parents=True, exist_ok=True)
                
                timeout_count = 0
                if timeout_marker_path.exists():
                    try:
                        timeout_data = _read_json(timeout_marker_path)
                        timeout_count = int(timeout_data.get("timeouts", 0) or 0)
                    except (OSError, json.JSONDecodeError, ValueError, TypeError):
                        pass
                
                timeout_count += 1
                timeout_data = {
                    "timeouts": timeout_count,
                    "last_stage": error.stage,
                }
                _write_json(timeout_marker_path, timeout_data)
                
                # Write audit ORACLE_TIMEOUT event
                audit_event = {
                    "event_type": "ORACLE_TIMEOUT",
                    "request_id": request_id,
                    "request_hash": result.request_hash,
                    "timeout_count": timeout_count,
                    "stage": error.stage,
                }
                _append_oracle_audit(work_root, audit_event)
                
                # TASK 4: Don't retry in same run (cycle-based backoff)
                # Mark as skipped for this cycle, will retry in next supervisor cycle
                skipped_name = f"{req_path.stem}.skipped_timeout"
                req_path.rename(req_path.with_name(skipped_name))
                print(f"SKIPPED_TIMEOUT {request_id} timeout {timeout_count}/{ns.max_timeouts_per_request}")
                continue
            
            # Write audit ORACLE_ERROR event for non-timeout errors
            audit_event = {
                "event_type": "ORACLE_ERROR",
                "request_id": request_id,
                "request_hash": result.request_hash,
                "error_type": error.error_type,
                "error_message": error.error_message,
                "stage": error.stage,
                "attempt": int(state.get("by_request", {}).get(request_id, 0)) + 1,
                "http_code": error.http_code,
            }
            _append_oracle_audit(work_root, audit_event)
            
            # Mark request as skipped (don't move to failed, don't retry infinitely)
            skipped_name = f"{req_path.stem}.skipped_error"
            req_path.rename(req_path.with_name(skipped_name))
            print(f"SKIPPED {request_id} {error.error_type}: {error.error_message[:100]}")
            continue
        
        # TASK 3: Save to cache on success
        if not cache_hit and result.error is None:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_data = {
                "request_hash": result.request_hash,
                "response_hash": result.response_hash,
                "raw_response_text": result.raw_response_text,
                "parsed": result.parsed,
            }
            _write_json(cache_path, cache_data)

        parsed = dict(result.parsed)
        parsed["request_id"] = request_id
        if preflight_ctx_used:
            parsed["context_used"] = True
            # Oracle must not request additional context when preflight already provided it.
            if parsed.get("context_request") is not None:
                parsed["context_request"] = None
                parsed["oracle_semantic_warning"] = "requested_context_after_preflight_ignored"

        # Optional: request-based disclosure (single round).
        context_request = parsed.get("context_request")
        if (not preflight_ctx_used) and context_request is not None:
            # Build deterministic context_reply (scope-safe) and call oracle again.
            try:
                context_reply = build_context_reply(
                    repo_root=repo_root_from_meta,
                    context_request=context_request if isinstance(context_request, dict) else {},
                    scopes=req_obj.get("contract_scope"),
                    forbidden=req_obj.get("contract_forbidden"),
                    max_total_chars=8000,
                )
            except (ValueError, OSError, UnicodeDecodeError) as e:
                bad = {
                    "request_id": request_id,
                    "error": "oracle_context_request_invalid",
                    "detail": str(e),
                }
                resp_path = inbox / f"resp_{request_id}.invalid_context_request.json"
                _write_json(resp_path, bad)
                blocked_name = f"{req_path.stem}.blocked_context"
                req_path.rename(req_path.with_name(blocked_name))
                print(f"BLOCKED {request_id} invalid_context")
                continue

            # Persist the context reply for auditability.
            ctx_path = outbox / f"context_reply_{request_id}.json"
            if not ctx_path.exists():
                _write_json(ctx_path, {
                    "request_id": request_id,
                    "context_request": context_request,
                    "context_reply": context_reply,
                })

            req2 = dict(req_obj)
            req2["context_round"] = 1
            req2["context_reply"] = context_reply
            
            # TASK 3: Check cache for context round request
            request2_bytes = json.dumps(req2, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
            request2_hash = _guard_sha256_hex(request2_bytes)
            
            cache2_path = work_root / ".aurion" / "oracle" / "cache" / f"{request2_hash}.json"
            cache2_hit = False
            result2 = None
            
            if cache2_path.exists():
                try:
                    cache2_data = _read_json(cache2_path)
                    result2 = OracleCallResult(
                        request_hash=request2_hash,
                        response_hash=cache2_data.get("response_hash", ""),
                        raw_response_text=cache2_data.get("raw_response_text", ""),
                        parsed=cache2_data.get("parsed", {}),
                        error=None,
                    )
                    cache2_hit = True
                    _append_oracle_audit(work_root, {
                        "event_type": "ORACLE_CACHE_HIT",
                        "request_id": request_id,
                        "request_hash": request2_hash,
                        "context_round": 1,
                    })
                except (OSError, json.JSONDecodeError, ValueError, TypeError, KeyError):
                    pass
            
            # TASK 4: Check timeout budget for context round
            if not cache2_hit:
                timeout2_marker_path = work_root / ".aurion" / "oracle" / "timeouts" / f"{request2_hash}.json"
                timeout2_count = 0
                if timeout2_marker_path.exists():
                    try:
                        timeout2_data = _read_json(timeout2_marker_path)
                        timeout2_count = int(timeout2_data.get("timeouts", 0) or 0)
                    except (OSError, json.JSONDecodeError, ValueError, TypeError):
                        pass
                
                if timeout2_count >= int(ns.max_timeouts_per_request):
                    exhausted_path = req_path.with_suffix(req_path.suffix + ".oracle_timeout_exhausted")
                    if not exhausted_path.exists():
                        req_path.rename(exhausted_path)
                    _append_oracle_audit(work_root, {
                        "event_type": "ORACLE_TIMEOUT_EXHAUSTED",
                        "request_id": request_id,
                        "request_hash": request2_hash,
                        "timeouts": timeout2_count,
                        "context_round": 1,
                    })
                    print(f"EXHAUSTED {request_id} timeout budget exceeded ({timeout2_count} timeouts, context_round=1)")
                    continue
            
            # Call API if no cache hit
            if not cache2_hit:
                result2 = call_openai_oracle(request_obj=req2, model=str(ns.model), timeout_seconds=int(ns.timeout_seconds))
            
            # Handle error in second call
            if result2.error is not None:
                error = result2.error
                # TASK 4: Handle timeout for context round
                if error.error_type in ("TimeoutError", "socket.timeout"):
                    timeout2_marker_path = work_root / ".aurion" / "oracle" / "timeouts" / f"{result2.request_hash}.json"
                    timeout2_marker_path.parent.mkdir(parents=True, exist_ok=True)
                    
                    timeout2_count = 0
                    if timeout2_marker_path.exists():
                        try:
                            timeout2_data = _read_json(timeout2_marker_path)
                            timeout2_count = int(timeout2_data.get("timeouts", 0) or 0)
                        except (OSError, json.JSONDecodeError, ValueError, TypeError):
                            pass
                    
                    timeout2_count += 1
                    timeout2_data = {
                        "timeouts": timeout2_count,
                        "last_stage": error.stage,
                    }
                    _write_json(timeout2_marker_path, timeout2_data)
                    
                    audit_event = {
                        "event_type": "ORACLE_TIMEOUT",
                        "request_id": request_id,
                        "request_hash": result2.request_hash,
                        "timeout_count": timeout2_count,
                        "stage": error.stage,
                        "context_round": 1,
                    }
                    _append_oracle_audit(work_root, audit_event)
                    
                    skipped_name = f"{req_path.stem}.skipped_timeout"
                    req_path.rename(req_path.with_name(skipped_name))
                    print(f"SKIPPED_TIMEOUT {request_id} timeout {timeout2_count}/{ns.max_timeouts_per_request} (context_round=1)")
                    continue
                
                audit_event = {
                    "event_type": "ORACLE_ERROR",
                    "request_id": request_id,
                    "request_hash": result2.request_hash,
                    "error_type": error.error_type,
                    "error_message": error.error_message,
                    "stage": error.stage,
                    "attempt": int(state.get("by_request", {}).get(request_id, 0)) + 1,
                    "http_code": error.http_code,
                    "context_round": 1,
                }
                _append_oracle_audit(work_root, audit_event)
                
                skipped_name = f"{req_path.stem}.skipped_error"
                req_path.rename(req_path.with_name(skipped_name))
                print(f"SKIPPED {request_id} {error.error_type} (context_round=1): {error.error_message[:100]}")
                continue
            
            # TASK 3: Save to cache on success (context round)
            if not cache2_hit and result2.error is None:
                cache2_path.parent.mkdir(parents=True, exist_ok=True)
                cache2_data = {
                    "request_hash": result2.request_hash,
                    "response_hash": result2.response_hash,
                    "raw_response_text": result2.raw_response_text,
                    "parsed": result2.parsed,
                }
                _write_json(cache2_path, cache2_data)
            
            parsed = dict(result2.parsed)
            parsed["request_id"] = request_id
            # Hard stop: no second context request.
            if parsed.get("context_request") is not None:
                # Do not block the organism. Treat the second context request as a
                # malformed oracle response and continue with whatever candidates were
                # provided (context is already maximally disclosed for this run).
                parsed["context_request"] = None
                parsed["oracle_semantic_warning"] = "requested_context_twice_ignored"

            # Mark that context was used.
            parsed["context_used"] = True

        # ---- Validate proposals (single or candidates) ----
        from aurion.tools.oracle_loop_guard import validate_patch_bundle_policy

        def _validate_one_bundle(pb: Dict[str, Any]) -> tuple[bool, List[str]]:
            ok, errs = validate_patch_bundle_policy(
                patch_bundle=pb,
                scopes=req_obj.get("contract_scope"),
                forbidden=req_obj.get("contract_forbidden"),
            )
            return ok, list(errs)
        
        def _is_empty_patch_bundle(pb: Dict[str, Any]) -> bool:
            """Check if patch_bundle is empty (both writes and deletes are empty or missing)."""
            if not isinstance(pb, dict):
                return True
            writes = pb.get("writes", [])
            deletes = pb.get("deletes", [])
            return (not writes or len(writes) == 0) and (not deletes or len(deletes) == 0)
        
        def _check_empty_patch_bundle_in_parsed(parsed_obj: Dict[str, Any]) -> bool:
            """Check if parsed response contains empty patch bundles."""
            if isinstance(parsed_obj.get("patch_bundle"), dict):
                return _is_empty_patch_bundle(parsed_obj.get("patch_bundle"))
            elif isinstance(parsed_obj.get("candidates"), list):
                for c in parsed_obj.get("candidates"):
                    if isinstance(c, dict):
                        pb = c.get("patch_bundle")
                        if isinstance(pb, dict) and not _is_empty_patch_bundle(pb):
                            return False  # At least one non-empty
                # All candidates are empty or no candidates
                return True
            return True  # No patch_bundle or candidates

        if isinstance(parsed.get("patch_bundle"), dict):
            patch_bundle = parsed.get("patch_bundle")
            ok_policy, policy_errs = _validate_one_bundle(patch_bundle)
            if not ok_policy:
                bad = {
                    "request_id": request_id,
                    "error": "oracle_patch_bundle_violates_policy",
                    "policy_errors": policy_errs,
                    "baseline_diff_hash": diff_hash,
                }
                resp_path = inbox / f"resp_{request_id}.invalid_policy.json"
                _write_json(resp_path, bad)
                # Do NOT permanently block: record as sent and allow future retries
                # (next runs may generate better evidence/context and new requests).
                state = record_oracle_send(state=state, request_id=request_id, diff_hash=diff_hash)
                save_oracle_state(work_root, state)
                sent_invalid_path = req_path.with_suffix(req_path.suffix + ".sent_invalid_policy")
                try:
                    req_path.rename(sent_invalid_path)
                except FileExistsError:
                    req_bytes = _guard_canonical_json_bytes(req_obj)
                    req_hash8 = _guard_sha256_hex(req_bytes)[:8]
                    dup_path = req_path.with_suffix(req_path.suffix + f".sent_invalid_policy_dup_{req_hash8}")
                    req_path.rename(dup_path)
                    _append_oracle_audit(work_root, {
                        "event_type": "ORACLE_OUTBOX_COLLISION",
                        "request_id": request_id,
                        "original_path": req_path.name,
                        "duplicate_path": dup_path.name,
                        "hash8": req_hash8,
                    })
                processed += 1
                print(f"REJECTED {request_id} invalid_policy")
                continue
            parsed["patch_bundle_hash"] = hash_patch_bundle(patch_bundle)

        elif isinstance(parsed.get("candidates"), list):
            valid: List[Dict[str, Any]] = []
            rejected: List[Dict[str, Any]] = []
            for c in parsed.get("candidates"):
                if not isinstance(c, dict):
                    continue
                pb = c.get("patch_bundle")
                if not isinstance(pb, dict):
                    continue
                ok_policy, policy_errs = _validate_one_bundle(pb)
                if not ok_policy:
                    rejected.append({"candidate": c, "policy_errors": policy_errs})
                    continue
                ch = hash_patch_bundle(pb)
                c2 = dict(c)
                c2["patch_bundle_hash"] = ch
                valid.append(c2)

            if not valid:
                bad = {
                    "request_id": request_id,
                    "error": "oracle_all_candidates_invalid_policy",
                    "rejected": rejected,
                    "baseline_diff_hash": diff_hash,
                }
                resp_path = inbox / f"resp_{request_id}.invalid_policy.json"
                _write_json(resp_path, bad)
                state = record_oracle_send(state=state, request_id=request_id, diff_hash=diff_hash)
                save_oracle_state(work_root, state)
                sent_invalid_path = req_path.with_suffix(req_path.suffix + ".sent_invalid_policy")
                try:
                    req_path.rename(sent_invalid_path)
                except FileExistsError:
                    req_bytes = _guard_canonical_json_bytes(req_obj)
                    req_hash8 = _guard_sha256_hex(req_bytes)[:8]
                    dup_path = req_path.with_suffix(req_path.suffix + f".sent_invalid_policy_dup_{req_hash8}")
                    req_path.rename(dup_path)
                    _append_oracle_audit(work_root, {
                        "event_type": "ORACLE_OUTBOX_COLLISION",
                        "request_id": request_id,
                        "original_path": req_path.name,
                        "duplicate_path": dup_path.name,
                        "hash8": req_hash8,
                    })
                processed += 1
                print(f"REJECTED {request_id} invalid_policy")
                continue
            parsed["candidates"] = valid
        else:
            bad = {
                "request_id": request_id,
                "error": "oracle_response_missing_patch_or_candidates",
                "raw": parsed,
            }
            resp_path = inbox / f"resp_{request_id}.bad.json"
            _write_json(resp_path, bad)
            # Still mark as sent (it was a network call).
            state = record_oracle_send(state=state, request_id=request_id, diff_hash=diff_hash)
            save_oracle_state(work_root, state)
            _safe_rename_to_sent(req_path=req_path, req_obj=req_obj, work_root=work_root)
            processed += 1
            print(f"OK {request_id} (bad_response)")
            continue
        
        # FIX B: Check for empty_patch_bundle after all validations
        if _check_empty_patch_bundle_in_parsed(parsed):
            # Get current attempt count (before recording this send)
            by_request = state.get("by_request", {})
            attempt_count = int(by_request.get(request_id, 0)) if isinstance(by_request, dict) else 0
            
            if attempt_count >= int(ns.max_attempts) - 1:  # -1 because we're about to record this attempt
                # Max attempts exhausted - mark as invalid
                invalid_obj = {
                    "request_id": request_id,
                    "error": "INVALID_ORACLE_RESPONSE_EMPTY_PATCH",
                    "baseline_diff_hash": diff_hash,
                    "attempts_exhausted": attempt_count + 1,
                    "parsed": parsed,
                }
                resp_path = inbox / f"resp_{request_id}.oracle_invalid_empty_patch.json"
                _write_json(resp_path, invalid_obj)
                # Audit event
                _append_oracle_audit(work_root, {
                    "event_type": "ORACLE_INVALID_EMPTY_PATCH",
                    "request_id": request_id,
                    "attempts": attempt_count + 1,
                    "baseline_diff_hash": diff_hash,
                })
                state = record_oracle_send(state=state, request_id=request_id, diff_hash=diff_hash)
                save_oracle_state(work_root, state)
                _safe_rename_to_sent(req_path=req_path, req_obj=req_obj, work_root=work_root)
                processed += 1
                print(f"INVALID {request_id} empty_patch_bundle (attempts_exhausted)")
                continue
            else:
                # Record this attempt and retry in next run with stronger prompt
                # Modify request for next retry by adding instruction override
                # For now, just record and let next run handle retry
                state = record_oracle_send(state=state, request_id=request_id, diff_hash=diff_hash)
                save_oracle_state(work_root, state)
                # Don't mark as sent yet - keep in outbox for retry
                # But add a marker for retry
                retry_marker = req_path.with_suffix(req_path.suffix + ".retry_empty_patch")
                if not retry_marker.exists():
                    retry_marker.write_text("", encoding="utf-8")
                _append_oracle_audit(work_root, {
                    "event_type": "ORACLE_EMPTY_PATCH_DETECTED",
                    "request_id": request_id,
                    "attempt": attempt_count + 1,
                    "will_retry": True,
                })
                processed += 1
                print(f"EMPTY_PATCH {request_id} (will_retry attempt {attempt_count + 2})")
                continue
        # ---- Dedup / stuck-oracle guard across all bundles returned ----
        bundles: List[str] = []
        if isinstance(parsed.get("patch_bundle_hash"), str):
            bundles = [str(parsed.get("patch_bundle_hash"))]
        elif isinstance(parsed.get("candidates"), list):
            for c in parsed.get("candidates"):
                if isinstance(c, dict) and isinstance(c.get("patch_bundle_hash"), str):
                    bundles.append(str(c.get("patch_bundle_hash")))
        bundles = sorted(list(dict.fromkeys(bundles)))

        # Determine if ANY bundle is allowed. We will filter candidates.
        allowed_bundles: List[str] = []
        blocked_reasons: Dict[str, Any] = {}
        for bh in bundles:
            patch_decision = decide_oracle_accept_patch(
                state=state,
                diff_hash=diff_hash,
                bundle_hash=bh,
                max_same_bundle=int(ns.max_same_bundle),
            )
            if patch_decision.allowed:
                allowed_bundles.append(bh)
            else:
                blocked_reasons[bh] = {
                    "reason": patch_decision.reason,
                    "seen_count_for_diff": patch_decision.seen_count_for_diff,
                    "max_same_bundle": patch_decision.max_same_bundle,
                }

        if not allowed_bundles:
            blocked = {
                "request_id": request_id,
                "blocked": True,
                "reason": "stuck_oracle_same_patch_repeated",
                "baseline_diff_hash": diff_hash,
                "blocked_bundles": blocked_reasons,
            }
            resp_path = inbox / f"resp_{request_id}.blocked.json"
            _write_json(resp_path, blocked)
            blocked_name = f"{req_path.stem}.blocked"
            req_path.rename(req_path.with_name(blocked_name))
            print(f"BLOCKED {request_id} stuck_oracle")
            continue

        # Apply filtering to candidates.
        if isinstance(parsed.get("candidates"), list):
            parsed["candidates"] = [
                c for c in parsed.get("candidates") if isinstance(c, dict) and c.get("patch_bundle_hash") in allowed_bundles
            ]
            if not parsed["candidates"]:
                blocked = {
                    "request_id": request_id,
                    "blocked": True,
                    "reason": "all_candidates_blocked_by_stuck_guard",
                    "baseline_diff_hash": diff_hash,
                }
                resp_path = inbox / f"resp_{request_id}.blocked.json"
                _write_json(resp_path, blocked)
                blocked_name = f"{req_path.stem}.blocked"
                req_path.rename(req_path.with_name(blocked_name))
                print(f"BLOCKED {request_id} stuck_oracle")
                continue

        # Dedup heuristic: only for single-bundle responses.
        dedup_of = None
        if diff_hash is not None and isinstance(parsed.get("patch_bundle_hash"), str):
            first_map = state.get("by_diff_bundle_first")
            if isinstance(first_map, dict):
                per_first = first_map.get(diff_hash)
                if isinstance(per_first, dict):
                    v = per_first.get(parsed.get("patch_bundle_hash"))
                    if isinstance(v, str) and v and v != request_id:
                        dedup_of = v

        # Record all bundles returned.
        for bh in allowed_bundles:
            state = record_oracle_patch_response(
                state=state,
                request_id=request_id,
                diff_hash=diff_hash,
                bundle_hash=bh,
            )
        save_oracle_state(work_root, state)

        if dedup_of is not None:
            dedup_obj = {
                "request_id": request_id,
                "dedup_of": dedup_of,
                "baseline_diff_hash": diff_hash,
                "patch_bundle_hash": parsed.get("patch_bundle_hash"),
            }
            resp_path = inbox / f"resp_{request_id}.dedup.json"
            _write_json(resp_path, dedup_obj)
            dedup_path = req_path.with_suffix(req_path.suffix + ".dedup")
            try:
                req_path.rename(dedup_path)
            except FileExistsError:
                req_bytes = _guard_canonical_json_bytes(req_obj)
                req_hash8 = _guard_sha256_hex(req_bytes)[:8]
                dup_path = req_path.with_suffix(req_path.suffix + f".dedup_dup_{req_hash8}")
                req_path.rename(dup_path)
                _append_oracle_audit(work_root, {
                    "event_type": "ORACLE_OUTBOX_COLLISION",
                    "request_id": request_id,
                    "original_path": req_path.name,
                    "duplicate_path": dup_path.name,
                    "hash8": req_hash8,
                })
            state = record_oracle_send(state=state, request_id=request_id, diff_hash=diff_hash)
            save_oracle_state(work_root, state)
            processed += 1
            print(f"DEDUP {request_id} -> {dedup_of}")
            continue

        resp_path = inbox / f"resp_{request_id}.json"
        _write_json(resp_path, parsed)

        state = record_oracle_send(state=state, request_id=request_id, diff_hash=diff_hash)
        save_oracle_state(work_root, state)

        # Mark the request as processed (safe rename on Windows).
        # Use full_req_obj for hash computation (includes both meta and payload)
        _safe_rename_to_sent(req_path=req_path, req_obj=full_req_obj, work_root=work_root)
        
        # FIX E: Archive sent requests (deterministic)
        # Move original req_*.json to archive/outbox/ after .sent marker is created
        archive_outbox = oracle_root / "archive" / "outbox"
        archive_outbox.mkdir(parents=True, exist_ok=True)
        sent_path = req_path.with_suffix(req_path.suffix + ".sent")
        if sent_path.exists() and req_path.exists():
            # Move original request file to archive
            archive_path = archive_outbox / req_path.name
            # Handle conflicts deterministically
            if archive_path.exists():
                req_bytes = _guard_canonical_json_bytes(full_req_obj)
                req_hash8 = _guard_sha256_hex(req_bytes)[:8]
                archive_path = archive_outbox / f"{req_path.stem}.{req_hash8}{req_path.suffix}"
            try:
                req_path.rename(archive_path)
            except (OSError, FileNotFoundError):
                pass  # Already moved or doesn't exist
        
        processed += 1
        print(f"OK {request_id}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
