from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


def _normalize_rel_path(p: str) -> str:
    # Normalize to posix-style relative paths.
    return p.replace('\\', '/').lstrip('./')


def _path_within_policy(rel_posix: str, scopes: Optional[Sequence[str]], forbidden: Optional[Sequence[str]]) -> bool:
    rp = _normalize_rel_path(rel_posix)
    if forbidden is not None:
        for f in forbidden:
            ff = _normalize_rel_path(str(f))
            if ff and rp.startswith(ff):
                return False
    if scopes is None:
        return True
    for s in scopes:
        ss = _normalize_rel_path(str(s))
        if ss and rp.startswith(ss):
            return True
    return False


def _extract_code_snippets(
    *,
    repo_root: Path,
    file_refs: Iterable[str],
    scopes: Optional[Sequence[str]],
    forbidden: Optional[Sequence[str]],
    max_snippets: int,
    max_total_chars: int,
) -> List[Dict[str, Any]]:
    """Extract small code snippets around referenced file:line locations.

    Deterministic ordering:
      - sort by normalized path then line
    Limits:
      - max_snippets
      - max_total_chars across all snippet texts
    """
    locs: List[Tuple[str, int]] = []
    for ref in file_refs:
        if not isinstance(ref, str):
            continue
        parts = ref.rsplit(':', 1)
        if len(parts) != 2:
            continue
        path_part, ln_part = parts[0], parts[1]
        try:
            ln = int(ln_part)
        except ValueError:
            continue
        if ln <= 0:
            continue
        rel = _normalize_rel_path(path_part)
        if not rel or rel.startswith('..'):
            continue
        if not _path_within_policy(rel, scopes, forbidden):
            continue
        locs.append((rel, ln))

    # Deterministic unique + sort.
    uniq: List[Tuple[str, int]] = []
    seen: set[str] = set()
    for rel, ln in sorted(locs, key=lambda t: (t[0], t[1])):
        key = f"{rel}:{ln}"
        if key in seen:
            continue
        seen.add(key)
        uniq.append((rel, ln))

    snippets: List[Dict[str, Any]] = []
    total = 0
    for rel, ln in uniq:
        if len(snippets) >= max_snippets:
            break
        abs_path = (repo_root / rel).resolve()
        # Never allow escaping repo_root.
        try:
            abs_path.relative_to(repo_root.resolve())
        except ValueError:
            continue
        if not abs_path.exists() or not abs_path.is_file():
            continue
        try:
            lines = abs_path.read_text(encoding='utf-8').splitlines()
        except OSError:
            continue
        # Window: 4 lines before/after.
        start = max(1, ln - 4)
        end = min(len(lines), ln + 4)
        out_lines: List[str] = []
        for i in range(start, end + 1):
            # 1-indexed
            out_lines.append(f"{i}: {lines[i-1]}")
        text = "\n".join(out_lines)
        if total + len(text) > max_total_chars:
            break
        total += len(text)
        snippets.append({"path": rel, "line": ln, "start_line": start, "end_line": end, "text": text})

    return snippets


def _canonical_json_bytes(obj: Any) -> bytes:
    """Deterministic JSON encoding.

    This is tooling-scope canonicalization (human-friendly + stable diffs):
    - sort_keys=True
    - ensure_ascii=False
    - separators pinned
    """
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _sha256_hex(data: bytes) -> str:
    h = hashlib.sha256()
    h.update(data)
    return h.hexdigest()


def _ensure_dirs(base: Path) -> Tuple[Path, Path]:
    outbox = base / "outbox"
    inbox = base / "inbox"
    outbox.mkdir(parents=True, exist_ok=True)
    inbox.mkdir(parents=True, exist_ok=True)
    return outbox, inbox


@dataclass(frozen=True)
class OracleRequestResult:
    request_id: str
    request_path: str  # relative posix
    request_hash: str


@dataclass(frozen=True)
class OracleIngestResult:
    created: int
    skipped: int
    backlog_files: Tuple[str, ...]


def write_oracle_request(
    *,
    work_root: Path,
    seq: int,
    contract_id: str,
    verdict: str,
    baseline_hash: Optional[str],
    baseline_diff: Optional[Dict[str, Any]],
    test_results: Optional[List[Dict[str, Any]]],
    policy_errors: Optional[List[str]],
    gate_errors: Optional[List[str]],
    contract_scope: Optional[Sequence[str]] = None,
    contract_forbidden: Optional[Sequence[str]] = None,
    repo_root: Optional[Path] = None,
    repro_bundle: Optional[Dict[str, Any]] = None,
    is_meta_item: bool = False,
) -> OracleRequestResult:
    """Write a deterministic oracle request JSON into work_root/.aurion/oracle/outbox.

    The request is designed to be sent to an external Oracle (e.g., OpenAI) later.
    This function never calls the network.
    
    Design: Split request into:
    - meta (local only): includes repo_root, work_root, cwd, created_by
    - payload (sent to OpenAI): contains contract_scope, forbidden, evidence_pack, etc.
    - request_hash is computed ONLY from payload canonical JSON (stable across machines).
    """
    import os
    oracle_root = work_root / ".aurion" / "oracle"
    outbox, _inbox = _ensure_dirs(oracle_root)

    baseline_diff_hash: Optional[str] = None
    if baseline_diff is not None:
        baseline_diff_hash = _sha256_hex(_canonical_json_bytes(baseline_diff))

    scope_list = None
    if contract_scope is not None:
        scope_list = [str(x) for x in contract_scope]
    forbidden_list = None
    if contract_forbidden is not None:
        forbidden_list = [str(x) for x in contract_forbidden]

    # PAYLOAD: what gets sent to OpenAI (must be stable across machines)
    payload: Dict[str, Any] = {
        "seq": int(seq),
        "contract_id": contract_id,
        "verdict": verdict,
        "baseline_hash": baseline_hash,
        "baseline_diff": baseline_diff,
        "baseline_diff_hash": baseline_diff_hash,
        "contract_scope": scope_list,
        "contract_forbidden": forbidden_list,
        "test_results": test_results,
        "policy_errors": policy_errors,
        "gate_errors": gate_errors,
        "repro_bundle": repro_bundle,
        "is_meta_item": bool(is_meta_item),  # Flag for self-diagnosis mode
    }

    # Minimal failing evidence extraction (deterministic):
    # - collect failures + file_refs + output excerpt lines from test_results
    # - optionally attach small scoped code snippets from repo_root
    failures: List[str] = []
    file_refs: List[str] = []
    excerpts: List[str] = []
    if isinstance(test_results, list):
        for tr in test_results:
            if not isinstance(tr, dict):
                continue
            for f in tr.get('failures', []) if isinstance(tr.get('failures'), list) else []:
                if isinstance(f, str) and f not in failures:
                    failures.append(f)
            for r in tr.get('file_refs', []) if isinstance(tr.get('file_refs'), list) else []:
                if isinstance(r, str) and r not in file_refs:
                    file_refs.append(r)
            for line in tr.get('output_excerpt', []) if isinstance(tr.get('output_excerpt'), list) else []:
                if isinstance(line, str):
                    excerpts.append(line)

    # Deterministic ordering.
    failures_sorted = tuple(sorted(failures))
    file_refs_sorted = tuple(sorted([_normalize_rel_path(x) for x in file_refs]))
    # Keep excerpt bounded.
    excerpt_lines = tuple(excerpts[-120:])

    snippets: List[Dict[str, Any]] = []
    if repo_root is not None:
        snippets = _extract_code_snippets(
            repo_root=repo_root,
            file_refs=file_refs_sorted,
            scopes=contract_scope,
            forbidden=contract_forbidden,
            max_snippets=5,
            max_total_chars=4000,
        )

    payload["evidence"] = {
        "failing_tests": list(failures_sorted),
        "file_refs": list(file_refs_sorted),
        "output_excerpt": list(excerpt_lines),
        "snippets": snippets,
    }
    # Evidence Reasoner V1 (informational, deterministic):
    # Build a normalized evidence_pack + hash for oracle/scoring/dedup.
    try:
        from aurion.evidence.reasoner_v1 import build_evidence_pack_v1
        ev = build_evidence_pack_v1(
            verdict=str(verdict),
            baseline_hash=baseline_hash,
            baseline_diff_hash=baseline_diff_hash,
            test_results=test_results,
            policy_errors=policy_errors,
            gate_errors=gate_errors,
        )
        payload["evidence_pack"] = ev.pack
        payload["evidence_pack_hash"] = ev.pack_hash
    except ImportError:
        # Evidence module is optional; never block core.
        pass
    
    # Build payload_base without request_id for base hash computation
    payload_base = dict(payload)
    
    # Compute base_hash from payload_base (without request_id)
    payload_base_bytes = _canonical_json_bytes(payload_base)
    base_hash = _sha256_hex(payload_base_bytes)
    
    # Generate request_id from base_hash
    request_id = f"oracle_{seq:06d}_{contract_id}_{base_hash[:12]}"
    
    # Add request_id to payload
    payload["request_id"] = request_id
    
    # Compute request_hash from payload WITH request_id (as stored)
    payload_bytes = _canonical_json_bytes(payload)
    request_hash = _sha256_hex(payload_bytes)

    # META: local-only metadata (NOT sent to OpenAI, NOT hashed into request_hash)
    meta: Dict[str, Any] = {
        "repo_root": str(Path.cwd()) if repo_root is None else str(repo_root.resolve()),
        "work_root": str(work_root.resolve()),
        "cwd": os.getcwd(),
        "created_by": "write_oracle_request",
    }

    # Full request object (meta + payload) for local storage
    full_request: Dict[str, Any] = {
        "meta": meta,
        "payload": payload,
    }

    # Deterministic filename.
    fname = f"req_{request_id}.json"
    path = outbox / fname
    path.write_text(
        json.dumps(full_request, indent=2, sort_keys=True, ensure_ascii=False),
        encoding="utf-8",
    )
    rel = path.relative_to(work_root).as_posix()
    return OracleRequestResult(request_id=request_id, request_path=rel, request_hash=request_hash)


def _create_meta_evidence_improvement_item(
    *,
    ctx1_no_accept_requests: List[Dict[str, Any]],
    queue_root: Path,
    work_root: Path,
) -> Optional[Path]:
    """Create a META_EVIDENCE_IMPROVEMENT backlog item when evidence quality prevents execution.
    
    This is called when created == 0 after ctx1 was used and no candidates were ACCEPTed.
    The META item suggests improvements to evidence quality.
    """
    backlog_dir = queue_root / "backlog"
    backlog_dir.mkdir(parents=True, exist_ok=True)
    
    # Deterministic ID based on request IDs and gate decisions
    meta_payload = {
        "ctx1_requests": ctx1_no_accept_requests,
        "observed_problem": "All oracle candidates rejected or need_more after ctx1",
    }
    meta_hash = _sha256_hex(_canonical_json_bytes(meta_payload))
    meta_id = f"META_EVIDENCE_{meta_hash[:16]}"
    
    # FIX D: Check if META item already exists in backlog+done+failed (idempotent)
    queue_root = backlog_dir.parent
    done_dir = queue_root / "done"
    failed_dir = queue_root / "failed"
    
    # Check backlog
    existing_backlog = list(backlog_dir.glob("META_EVIDENCE_*.json"))
    # Check done
    existing_done = []
    if done_dir.exists():
        existing_done = [p for p in done_dir.iterdir() if p.is_file() and "META_EVIDENCE" in p.name and p.name.endswith(".json")]
    # Check failed
    existing_failed = []
    if failed_dir.exists():
        existing_failed = [p for p in failed_dir.iterdir() if p.is_file() and "META_EVIDENCE" in p.name and p.name.endswith(".json")]
    
    # Check all existing META items
    for existing_path in sorted(existing_backlog + existing_done + existing_failed, key=lambda p: p.name):
        try:
            existing_item = json.loads(existing_path.read_text(encoding="utf-8"))
            if existing_item.get("type") == "META_EVIDENCE_IMPROVEMENT":
                existing_id = existing_item.get("id", "")
                # Check if it's for the same problem (same hash prefix)
                if meta_id.startswith(existing_id.split("_")[0] + "_") if existing_id else False:
                    return None  # Already exists
        except (OSError, json.JSONDecodeError, KeyError):
            continue
    
    # Create META work item
    meta_item: Dict[str, Any] = {
        "type": "META_EVIDENCE_IMPROVEMENT",
        "id": meta_id,
        "goal": "Improve evidence quality to enable executable candidates",
        "observed_problem": "All oracle candidates rejected or need_more after ctx1",
        "suggested_actions": [
            "Add stronger invariants",
            "Add explicit expected outputs",
            "Add golden examples",
            "Clarify scope boundaries"
        ],
        "scope": [
            "aurion/evidence",
            "aurion/tools/oracle_*",
            "README_RUN_WINDOWS.md"
        ],
        "priority": 999999,  # HIGH priority (higher than normal items)
        "source": "evidence_reasoner_v2",
        "constraints": {"no_nondeterminism": True},
        "max_iterations": 1,
        "risk_level": "LOW",
        "smoke": False,  # META není smoke
        "success_criteria": [
            "test_suite_pass",  # required for policy gate
            "scoreboard_no_regressions",
            "scoreboard_improved",
        ],
        "required_tests": ["core_smoke"],  # FIX 3: not empty
        "meta_payload": meta_payload,
    }
    
    # Deterministic filename
    fname = f"{meta_id}.json"
    out_path = backlog_dir / fname
    if out_path.exists():
        return None  # Already exists
    
    out_path.write_text(
        json.dumps(meta_item, indent=2, sort_keys=True, ensure_ascii=False),
        encoding="utf-8",
    )
    return out_path


def ingest_oracle_inbox(
    *,
    queue_root: Path,
    work_root: Path,
    default_scope: Sequence[str],
    risk_level: str,
    required_tests: Sequence[str],
) -> OracleIngestResult:
    """Ingest oracle responses from work_root/.aurion/oracle/inbox into queue/backlog.

    Response schema (JSON):
      Single:
        {"request_id": "...", "patch_bundle": {"writes": [...], "deletes": [...]}}
      Multi-candidate:
        {"request_id": "...", "candidates": [{"patch_bundle": {...}, "confidence": 0.5, "rationale": "..."}]}

    Files are processed in sorted filename order for determinism.
    After successful ingest, the response file is renamed with suffix ".ingested".
    """
    oracle_root = work_root / ".aurion" / "oracle"
    _outbox, inbox = _ensure_dirs(oracle_root)
    backlog_dir = queue_root / "backlog"
    backlog_dir.mkdir(parents=True, exist_ok=True)

    created = 0
    skipped = 0
    created_files: List[str] = []
    # Track requests that used ctx1 but had no ACCEPT candidates
    ctx1_no_accept_requests: List[Dict[str, Any]] = []
    # Track if we saw any blocked context scenarios (must not create META if blocked)
    saw_blocked_context = False

    for resp_path in sorted([p for p in inbox.glob("*.json") if p.is_file()], key=lambda p: p.name):
        try:
            raw = resp_path.read_text(encoding="utf-8")
            obj = json.loads(raw)
        except (OSError, json.JSONDecodeError):
            skipped += 1
            continue

        request_id = obj.get("request_id")
        if not isinstance(request_id, str) or not request_id.strip():
            skipped += 1
            continue

        # Normalize to a list of candidate dicts: {patch_bundle, confidence?, rationale?, patch_bundle_hash?}
        cand_list: List[Dict[str, Any]] = []
        if isinstance(obj.get('patch_bundle'), dict):
            cand_list = [{"patch_bundle": obj.get('patch_bundle')}]
        elif isinstance(obj.get('candidates'), list):
            for c in obj.get('candidates'):
                if not isinstance(c, dict):
                    continue
                pb = c.get('patch_bundle')
                if not isinstance(pb, dict):
                    continue
                c2 = dict(c)
                c2['patch_bundle'] = pb
                cand_list.append(c2)
        else:
            skipped += 1
            continue

        # Hardening: validate patch_bundle against scope/forbidden from the corresponding request.
        # Try to find original request (without _ctx1 suffix)
        base_request_id = request_id.rsplit('_ctx1', 1)[0] if '_ctx1' in request_id else request_id
        req_candidates = sorted([p for p in _outbox.glob(f"req_{base_request_id}.json*") if p.is_file()], key=lambda p: p.name)
        if not req_candidates:
            skipped += 1
            bad = resp_path.with_suffix(resp_path.suffix + '.no_request')
            if not bad.exists():
                resp_path.rename(bad)
            continue
        try:
            full_req_obj = json.loads(req_candidates[0].read_text(encoding='utf-8'))
            # Handle new structure: {meta: {...}, payload: {...}} or legacy flat structure
            if "meta" in full_req_obj and "payload" in full_req_obj:
                req_obj = full_req_obj["payload"]
                meta = full_req_obj.get("meta", {})
            else:
                # Legacy structure: treat entire object as payload (backward compatibility)
                req_obj = full_req_obj
                meta = {}
        except (OSError, json.JSONDecodeError):
            skipped += 1
            bad = resp_path.with_suffix(resp_path.suffix + '.bad_request')
            if not bad.exists():
                resp_path.rename(bad)
            continue
        from aurion.tools.oracle_loop_guard import validate_patch_bundle_policy
        scopes = req_obj.get('contract_scope')
        forbidden = req_obj.get('contract_forbidden')

        # Evidence for scoring.
        evidence_file_refs: List[str] = []
        tr = req_obj.get('test_results')
        if isinstance(tr, list):
            for t in tr:
                if not isinstance(t, dict):
                    continue
                for r in t.get('file_refs', []) if isinstance(t.get('file_refs'), list) else []:
                    if isinstance(r, str) and r not in evidence_file_refs:
                        evidence_file_refs.append(r)

        baseline_subset = req_obj.get('baseline_manifest_subset')
        subset_map: Dict[str, str] = {}
        if isinstance(baseline_subset, list):
            for it in baseline_subset:
                if not isinstance(it, dict):
                    continue
                p = it.get('path')
                h = it.get('baseline_sha256')
                if isinstance(p, str) and isinstance(h, str):
                    subset_map[_normalize_rel_path(p)] = h

        def _score_candidate(pb: Dict[str, Any], confidence: Any) -> int:
            # Deterministic score in integer points.
            base = 0
            if isinstance(confidence, (int, float)):
                # clamp
                c = float(confidence)
                if c < 0.0:
                    c = 0.0
                if c > 1.0:
                    c = 1.0
                base += int(c * 1000)
            paths: List[str] = []
            for w in pb.get('writes', []) if isinstance(pb.get('writes'), list) else []:
                if isinstance(w, dict) and isinstance(w.get('path'), str):
                    paths.append(_normalize_rel_path(w['path']))
            for d in pb.get('deletes', []) if isinstance(pb.get('deletes'), list) else []:
                if isinstance(d, dict) and isinstance(d.get('path'), str):
                    paths.append(_normalize_rel_path(d['path']))
            # unique sorted
            uniq = sorted(list(dict.fromkeys(paths)))
            for p in uniq:
                # reward targeting baseline-known files
                if p in subset_map:
                    base += 20
                else:
                    base += 2
                # reward touching referenced files
                for fr in evidence_file_refs:
                    if fr.startswith(p + ':') or fr == p:
                        base += 15
                        break
            # Mild penalty for large patches.
            base -= max(0, len(uniq) - 3) * 5
            return base

        # Filter candidates by policy, compute hashes + scores.
        scored: List[Dict[str, Any]] = []
        policy_rejected: List[Dict[str, Any]] = []
        from aurion.tools.oracle_loop_guard import hash_patch_bundle
        for c in cand_list:
            pb = c.get('patch_bundle')
            if not isinstance(pb, dict):
                continue
            ok_policy, policy_errs = validate_patch_bundle_policy(patch_bundle=pb, scopes=scopes, forbidden=forbidden)
            if not ok_policy:
                policy_rejected.append({
                    'patch_bundle': pb,
                    'policy_errors': policy_errs,
                })
                continue
            bh = hash_patch_bundle(pb)
            sc = _score_candidate(pb, c.get('confidence'))
            scored.append({
                'patch_bundle': pb,
                'patch_bundle_hash': bh,
                'confidence': c.get('confidence'),
                'rationale': c.get('rationale'),
                'score': sc,
            })

        # If all candidates rejected by policy (before gate), mark as policy rejection
        if not scored and policy_rejected:
            # If ctx1 was already used and we still have no ACCEPT-worthy candidates,
            # we must track this for META_EVIDENCE_IMPROVEMENT creation. This is NOT
            # a blocked-context scenario; it is a "no acceptable patch" scenario.
            context_round = int(req_obj.get('context_round', 0))
            context_round_used = context_round >= 1
            if context_round_used:
                ctx1_no_accept_requests.append({
                    'request_id': request_id,
                    'base_request_id': base_request_id,
                    'gate_decisions': [],
                    'policy_rejected': [
                        {
                            'policy_errors': list(pr.get('policy_errors', [])) if isinstance(pr, dict) else [],
                            'patch_bundle_hash': hash_patch_bundle(pr.get('patch_bundle')) if isinstance(pr, dict) and isinstance(pr.get('patch_bundle'), dict) else None,
                        }
                        for pr in policy_rejected
                    ],
                    'context_request': req_obj.get('context_request'),
                })
            skipped += 1
            rej_path = resp_path.with_suffix(resp_path.suffix + '.rejected')
            if not rej_path.exists():
                rej = {
                    'request_id': request_id,
                    'error': 'oracle_patch_bundle_violates_policy',
                    'policy_errors': ['no_valid_candidates'],
                }
                rej_path.write_text(json.dumps(rej, indent=2, sort_keys=True, ensure_ascii=False), encoding='utf-8')
                resp_path.rename(resp_path.with_suffix(resp_path.suffix + '.rejected_src'))
            continue

        # Evidence Reasoner V2 gate (optional): filter candidates before backlog creation.
        gate_res = None
        try:
            from aurion.evidence.reasoner_v2 import gate_candidates_v2
            # Get repo_root from meta for context_request building
            repo_root_from_meta = None
            if meta and "repo_root" in meta:
                repo_root_from_meta = Path(meta["repo_root"])
            
            # For gate, we need to pass repo_root via req_obj (temporary, for backward compat)
            # In the future, gate_candidates_v2 could accept repo_root as separate arg
            req_obj_for_gate = dict(req_obj)
            if repo_root_from_meta is not None:
                req_obj_for_gate["repo_root"] = str(repo_root_from_meta)
            
            gate_res = gate_candidates_v2(req_obj=req_obj_for_gate, candidates=scored)
            keep: List[Dict[str, Any]] = []
            for cand, dec in zip(scored, list(gate_res.decisions)):
                if dec.decision == "ACCEPT":
                    keep.append(cand)
            scored = keep
        except ImportError:
            pass
        except ValueError as e:
            # If repo_root is missing, log and skip gating (fallback behavior)
            # This should not happen in normal operation with new structure
            pass

        # If no ACCEPT candidates after gating, handle NEED_MORE or REJECT
        if not scored and gate_res is not None:
            # Check if any decision is NEED_MORE
            has_need_more = any(d.decision == "NEED_MORE" for d in gate_res.decisions)
            context_request = gate_res.context_request
            
            # Write audit artifact with gate decisions
            gated_artifact = {
                "request_id": request_id,
                "gate_hash": gate_res.gate_hash,
                "decisions": [
                    {
                        "candidate_index": i,
                        "decision": d.decision,
                        "reasons": list(d.reasons),
                    }
                    for i, d in enumerate(gate_res.decisions)
                ],
                "context_request": context_request,
            }
            gated_path = resp_path.with_suffix(resp_path.suffix + ".gated.json")
            gated_path.write_text(
                json.dumps(gated_artifact, indent=2, sort_keys=True, ensure_ascii=False),
                encoding="utf-8",
            )
            
            # Extract context_round from req_payload
            context_round = int(req_obj.get("context_round", 0))
            context_round_used = context_round >= 1
            
            # Extract gate verdict and reasons deterministically
            # Get first decision (all should be same verdict when no ACCEPT)
            gate_verdict = gate_res.decisions[0].decision if gate_res.decisions else "UNKNOWN"
            # Normalize reasons to sorted tuple of strings
            gate_reasons = tuple(sorted(set(r for d in gate_res.decisions for r in d.reasons)))
            
            # FIX C: Check for empty_patch_bundle after ctx1 - must go to .oracle_invalid_empty_patch_after_ctx1
            # Check both gate reasons and actual patch bundles
            has_empty_patch_reason = any("empty_patch" in reason.lower() or "empty_patch_bundle" in reason.lower() for reason in gate_reasons)
            # Also check if all candidates have empty patch bundles
            all_candidates_empty = True
            for c in cand_list:
                pb = c.get("patch_bundle")
                if isinstance(pb, dict):
                    writes = pb.get("writes", [])
                    deletes = pb.get("deletes", [])
                    if (writes and len(writes) > 0) or (deletes and len(deletes) > 0):
                        all_candidates_empty = False
                        break
            
            if (has_empty_patch_reason or all_candidates_empty) and context_round_used:
                # Empty patch bundle after ctx1 is invalid response, not blocked context
                invalid_path = resp_path.with_suffix(resp_path.suffix + ".oracle_invalid_empty_patch_after_ctx1")
                if not invalid_path.exists():
                    resp_path.rename(invalid_path)
                skipped += 1
                continue
            
            # Check for blocked context scenarios
            blocked_reason_patterns = (
                "evidence_sparse_after_context",
                "need_more_after_context_blocked",
                "context_round_used",
                "context_round_exhausted",
            )
            has_blocked_reason = any(pattern in reason for reason in gate_reasons for pattern in blocked_reason_patterns)
            blocked_context = context_round_used and (gate_verdict in ("NEED_MORE", "REJECT")) and has_blocked_reason
            
            # If blocked context, NEVER add to ctx1_no_accept_requests and mark as blocked
            if blocked_context:
                saw_blocked_context = True
                blocked_path = resp_path.with_suffix(resp_path.suffix + ".blocked_need_more")
                if not blocked_path.exists():
                    resp_path.rename(blocked_path)
                skipped += 1
                continue
            
            # If NEED_MORE and context_request exists, create context pull request
            if has_need_more and context_request is not None:
                if context_round_used:
                    # Block further context requests for this request_id
                    # This is blocked NEED_MORE - do NOT add to ctx1_no_accept_requests for META creation
                    saw_blocked_context = True
                    blocked_path = resp_path.with_suffix(resp_path.suffix + ".blocked_need_more")
                    if not blocked_path.exists():
                        resp_path.rename(blocked_path)
                    skipped += 1
                    continue
                
                # Get repo_root from meta for context pull
                repo_root_from_meta = None
                if meta and "repo_root" in meta:
                    repo_root_from_meta = Path(meta["repo_root"])
                
                # Create new outbox request for context pull (idempotent check)
                outbox = oracle_root / "outbox"
                ctx_req_id = f"{base_request_id}_ctx1"
                ctx_req_path = outbox / f"req_{ctx_req_id}.json"
                ctx_sent_path = ctx_req_path.with_suffix(ctx_req_path.suffix + ".sent")
                ctx_blocked = ctx_req_path.with_suffix(ctx_req_path.suffix + ".blocked")
                ctx_skipped = ctx_req_path.with_suffix(ctx_req_path.suffix + ".skipped_error")
                
                # Check if context request already exists in any form (including .sent)
                if ctx_sent_path.exists() or ctx_req_path.exists():
                    # Context request already processed or queued. If we still get NEED_MORE now,
                    # further disclosure is not available -> rename to .need_more_waiting
                    need_more_waiting = resp_path.with_suffix(resp_path.suffix + ".need_more_waiting")
                    if not need_more_waiting.exists():
                        resp_path.rename(need_more_waiting)
                    skipped += 1
                    continue
                
                if ctx_blocked.exists() or ctx_skipped.exists():
                    # Context request was blocked/skipped. Treat this as BLOCKED.
                    blocked_path = resp_path.with_suffix(resp_path.suffix + ".blocked_need_more")
                    if not blocked_path.exists():
                        resp_path.rename(blocked_path)
                    skipped += 1
                    continue
                
                # Create new context request (idempotent - checked all variants)
                # Use new structure: meta + payload
                ctx_payload = dict(req_obj)
                # IMPORTANT: the ctx request must have its own request_id.
                # Otherwise the poller dedup and state tracking treat it as the base request
                # and we can end up re-processing / renaming collisions on Windows.
                ctx_payload["request_id"] = ctx_req_id
                ctx_payload["base_request_id"] = base_request_id
                ctx_payload["context_round"] = 1
                ctx_payload["context_request"] = context_request
                # Remove context_reply if present (will be filled by context pull)
                ctx_payload.pop("context_reply", None)
                
                # Preserve meta from original request
                ctx_meta = dict(meta) if meta else {}
                ctx_full_req = {
                    "meta": ctx_meta,
                    "payload": ctx_payload,
                }
                
                ctx_req_path.write_text(
                    json.dumps(ctx_full_req, indent=2, sort_keys=True, ensure_ascii=False),
                    encoding="utf-8",
                )
                
                # Rename original response to .need_more_src
                need_more_src = resp_path.with_suffix(resp_path.suffix + ".need_more_src")
                if not need_more_src.exists():
                    resp_path.rename(need_more_src)
                
                skipped += 1
                continue
            else:
                # All REJECT: check if this is after ctx1 (for META tracking)
                # Only track if NOT blocked_context (already handled above)
                if context_round_used and not blocked_context:
                    ctx1_no_accept_requests.append({
                        "request_id": request_id,
                        "base_request_id": base_request_id,
                        "gate_decisions": [
                            {
                                "decision": d.decision,
                                "reasons": list(d.reasons),
                            }
                            for d in gate_res.decisions
                        ],
                        "context_request": context_request,
                    })
                # Rename to .rejected_by_gate_src
                rejected_src = resp_path.with_suffix(resp_path.suffix + ".rejected_by_gate_src")
                if not rejected_src.exists():
                    resp_path.rename(rejected_src)
                skipped += 1
                continue

        # Sort candidates by score DESC then bundle_hash ASC to break ties deterministically.
        scored.sort(key=lambda x: (-int(x['score']), str(x['patch_bundle_hash'])))

        # Extract contract_scope and contract_forbidden from request
        contract_scope = list(req_obj.get("contract_scope", default_scope))
        contract_forbidden = list(req_obj.get("contract_forbidden", []))
        
        # Generate success_criteria from patch_bundle (at least test_suite_pass)
        success_criteria = [
            "test_suite_pass",
            "scoreboard_no_regressions",
            "scoreboard_improved",
        ]
        
        for idx, cand in enumerate(scored, start=1):
            pb = cand['patch_bundle']
            wi: Dict[str, Any] = {
                'goal': f"Oracle fix for {request_id} (candidate {idx})",
                'scope': contract_scope if contract_scope else list(default_scope),
                'forbidden': contract_forbidden,
                'success_criteria': success_criteria,
                'constraints': {'no_nondeterminism': True},
                'max_iterations': 1,
                'risk_level': risk_level,
                'required_tests': list(required_tests),
                'priority': int(cand['score']),
                'patch_bundle': pb,
                'tags': ['oracle'],  # Tag oracle items
                'oracle': {
                    'request_id': request_id,
                    'candidate_rank': idx,
                    'patch_bundle_hash': cand['patch_bundle_hash'],
                    'confidence': cand.get('confidence'),
                    'rationale': cand.get('rationale'),
                    'score': int(cand['score']),
                },
            }
            wi_hash = _sha256_hex(_canonical_json_bytes(wi))
            fname = f"oracle_{request_id}_{idx:02d}_p{int(cand['score']):06d}_{wi_hash[:8]}.json"
            out_path = backlog_dir / fname
            if out_path.exists():
                skipped += 1
                continue
            out_path.write_text(json.dumps(wi, indent=2, sort_keys=True, ensure_ascii=False), encoding='utf-8')
            created += 1
            created_files.append(out_path.relative_to(queue_root).as_posix())

        # YES SOURCE OF TRUTH V1: Mark response as processed (even if created == 0)
        # This prevents infinite loops where response is processed repeatedly without creating work
        if created > 0:
            ingested = resp_path.with_suffix(resp_path.suffix + ".ingested")
            if not ingested.exists():
                resp_path.rename(ingested)
        else:
            # Response was valid but created no backlog items -> mark as processed_zero
            # This breaks the loop: response won't be processed again
            processed_zero = resp_path.with_suffix(resp_path.suffix + ".processed_zero")
            if not processed_zero.exists():
                resp_path.rename(processed_zero)

    # TASK 2: Create META_EVIDENCE_IMPROVEMENT item if created == 0 and ctx1 was used with no ACCEPT
    # BUT: NEVER create META if we saw any blocked_context scenarios
    if created == 0 and ctx1_no_accept_requests and not saw_blocked_context:
        # Create META backlog item
        meta_item = _create_meta_evidence_improvement_item(
            ctx1_no_accept_requests=ctx1_no_accept_requests,
            queue_root=queue_root,
            work_root=work_root,
        )
        if meta_item is not None:
            created += 1
            created_files.append(meta_item.relative_to(queue_root).as_posix())
    
    # FIX E: Archive processed responses (deterministic) - after all processing
    # Note: Archive moves happen at end of ingest cycle, not during processing
    # This allows tests to check files before they're archived
    # Archive is done by supervisor or separate cleanup process

    return OracleIngestResult(created=created, skipped=skipped, backlog_files=tuple(created_files))
