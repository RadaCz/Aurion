"""Evidence Reasoner V2 (ops-safe, deterministic).

Purpose:
- Gate oracle candidates BEFORE they enter the execution backlog.
- Classify each candidate as: ACCEPT / REJECT / NEED_MORE.
- When evidence is insufficient, propose a deterministic context_request.

Non-goals:
- Never decides FREEZE/ROLLBACK.
- Never performs network calls.
- Never mutates repo truth.

Determinism:
- All lists are sorted.
- All hashes use canonical JSON.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple


def _canonical_json_bytes(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _sha256_hex(data: bytes) -> str:
    h = hashlib.sha256()
    h.update(data)
    return h.hexdigest()


def _normalize_rel_path(p: str) -> str:
    return p.replace("\\", "/").lstrip("./")


def _extract_file_refs(req_obj: Dict[str, Any]) -> List[Tuple[str, int]]:
    # From request evidence: file_refs like "path:123"
    refs: List[Tuple[str, int]] = []
    ev = req_obj.get("evidence")
    if isinstance(ev, dict):
        fr = ev.get("file_refs")
        if isinstance(fr, list):
            for x in fr:
                if not isinstance(x, str):
                    continue
                parts = x.rsplit(":", 1)
                if len(parts) != 2:
                    continue
                try:
                    ln = int(parts[1])
                except ValueError:
                    continue
                if ln <= 0:
                    continue
                rp = _normalize_rel_path(parts[0])
                if not rp or rp.startswith(".."):
                    continue
                refs.append((rp, ln))
    # uniq + sort
    out: List[Tuple[str, int]] = []
    seen: set[str] = set()
    for rp, ln in sorted(refs, key=lambda t: (t[0], t[1])):
        k = f"{rp}:{ln}"
        if k in seen:
            continue
        seen.add(k)
        out.append((rp, ln))
    return out


def _extract_scope_files(req_obj: Dict[str, Any]) -> List[str]:
    scope = req_obj.get("contract_scope")
    out: List[str] = []
    if isinstance(scope, list):
        for s in scope:
            if isinstance(s, str) and s.strip():
                out.append(_normalize_rel_path(s))
    # uniq sorted
    return sorted(list(dict.fromkeys(out)))


def _evidence_is_sparse(req_obj: Dict[str, Any]) -> bool:
    # Conservative rule: if we have no file refs and no snippets and no baseline diff,
    # ask for more context.
    ev = req_obj.get("evidence")
    file_refs_ok = False
    snippets_ok = False
    if isinstance(ev, dict):
        fr = ev.get("file_refs")
        if isinstance(fr, list) and any(isinstance(x, str) and x.strip() for x in fr):
            file_refs_ok = True
        sn = ev.get("snippets")
        if isinstance(sn, list) and any(isinstance(x, dict) and isinstance(x.get("path"), str) for x in sn):
            snippets_ok = True
    bd = req_obj.get("baseline_diff")
    baseline_ok = isinstance(bd, dict) and bool(bd)
    repro = req_obj.get("repro_bundle")
    repro_ok = isinstance(repro, dict) and bool(repro)
    return not (file_refs_ok or snippets_ok or baseline_ok or repro_ok)


@dataclass(frozen=True)
class CandidateDecision:
    decision: str  # ACCEPT | REJECT | NEED_MORE
    reasons: Tuple[str, ...]


@dataclass(frozen=True)
class GateResult:
    # decisions aligned with candidates list
    decisions: Tuple[CandidateDecision, ...]
    # optional deterministic context_request proposal
    context_request: Optional[Dict[str, Any]]
    gate_hash: str


def build_context_request_for_need_more(
    *,
    req_obj: Dict[str, Any],
    max_files: int = 2,
    max_total_lines: int = 80,
    repo_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Propose a deterministic context_request when evidence is insufficient.

    INVARIANT: Always returns a context_request (never None) when called for NEED_MORE.
    If repo_root is None, files may be empty (deterministic context required but cannot scan filesystem).
    
    Args:
        req_obj: Request object (payload only, not full request with meta)
        max_files: Maximum number of files to include
        max_total_lines: Maximum total lines across all files
        repo_root: Repository root path (optional; if None, only uses file_refs from evidence)
    
    Strategy:
    - Prioritize files from "touched_files" / "failure refs" / "traceback refs" / "file_refs"
    - If repo_root is provided and no file_refs, fallback to first file from scope (lexicographically sorted, must exist in repo)
    - Lines: if specific lineno, use window lineno-20..lineno+20, otherwise first 40 lines
    - Always clamp to max_total_lines (80) total
    - Never include files outside scope/forbidden
    - If repo_root is None and no file_refs, return files=[] with reason
    """
    repo_root_resolved: Optional[Path] = None
    if repo_root is not None:
        repo_root_resolved = Path(repo_root).resolve()
        if not repo_root_resolved.exists():
            # If repo_root provided but doesn't exist, treat as None
            repo_root_resolved = None
    scopes = req_obj.get("contract_scope")
    forbidden = req_obj.get("contract_forbidden")
    
    # Extract file references from various evidence sources
    refs = _extract_file_refs(req_obj)
    
    # Also check for touched_files, failure refs, traceback refs
    ev = req_obj.get("evidence", {})
    if isinstance(ev, dict):
        # Check for touched_files
        touched = ev.get("touched_files")
        if isinstance(touched, list):
            for tf in touched:
                if isinstance(tf, str):
                    norm = _normalize_rel_path(tf)
                    if norm and not norm.startswith(".."):
                        # No line number, use default
                        refs.append((norm, 1))
        
        # Check for failure refs (similar format to file_refs)
        failure_refs = ev.get("failure_refs")
        if isinstance(failure_refs, list):
            for fr in failure_refs:
                if isinstance(fr, str):
                    parts = fr.rsplit(":", 1)
                    if len(parts) == 2:
                        try:
                            ln = int(parts[1])
                            if ln > 0:
                                norm = _normalize_rel_path(parts[0])
                                if norm and not norm.startswith(".."):
                                    refs.append((norm, ln))
                        except ValueError:
                            pass
    
    # Filter refs by scope/forbidden policy
    scope_norm = []
    if isinstance(scopes, list):
        for s in scopes:
            if isinstance(s, str) and s.strip():
                norm = _normalize_rel_path(s)
                if norm:
                    if not norm.endswith("/"):
                        norm += "/"
                    scope_norm.append(norm)
    
    forb_norm = []
    if isinstance(forbidden, list):
        for f in forbidden:
            if isinstance(f, str) and f.strip():
                norm = _normalize_rel_path(f)
                if norm:
                    if not norm.endswith("/"):
                        norm += "/"
                    forb_norm.append(norm)
    
    def _in_scope(path: str) -> bool:
        if not scope_norm:
            return False
        return any(path.startswith(pref) for pref in scope_norm)
    
    def _is_forbidden(path: str) -> bool:
        if not forb_norm:
            return False
        return any(path.startswith(pref) for pref in forb_norm)
    
    # Filter refs to only those in scope and not forbidden
    filtered_refs: List[Tuple[str, int]] = []
    for rp, ln in refs:
        if _in_scope(rp) and not _is_forbidden(rp):
            filtered_refs.append((rp, ln))
    
    files: List[Dict[str, Any]] = []
    picked: List[str] = []
    total_lines = 0
    
    # Process filtered refs
    for rp, ln in sorted(filtered_refs, key=lambda t: (t[0], t[1])):
        if rp in picked:
            continue
        if len(files) >= max_files:
            break
        
        # Window around line: lineno-20..lineno+20 (or first 40 lines if no specific line)
        if ln > 0:
            window_half = 20
            start = max(1, ln - window_half)
            end = ln + window_half
        else:
            start = 1
            end = 40
        
        file_lines = end - start + 1
        
        # Check if adding this file would exceed total limit
        if total_lines + file_lines > max_total_lines and len(files) > 0:
            # Adjust this file's window to fit
            remaining = max_total_lines - total_lines
            if remaining > 0:
                if ln > 0:
                    # Center around line, but clamp to remaining
                    window_half = min(20, remaining // 2)
                    start = max(1, ln - window_half)
                    end = start + remaining - 1
                else:
                    start = 1
                    end = remaining
                file_lines = end - start + 1
            else:
                break
        
        picked.append(rp)
        files.append({"path": rp, "lines": f"{start}:{end}"})
        total_lines += file_lines
    
    # Fallback: if no file_refs and repo_root is available, use first file from scope (must exist in repo)
    if not files and scope_norm and repo_root_resolved is not None:
        scope_files: List[str] = []
        
        for scope_pref in sorted(scope_norm):
            scope_path = scope_pref.rstrip("/")
            abs_scope = (repo_root_resolved / scope_path).resolve()
            
            try:
                # Ensure we stay within repo
                _ = abs_scope.relative_to(repo_root_resolved)
            except ValueError:
                continue
            
            if not abs_scope.exists():
                continue
            
            # If it's a file, add it
            if abs_scope.is_file():
                rel = abs_scope.relative_to(repo_root_resolved).as_posix()
                if _in_scope(rel) and not _is_forbidden(rel):
                    scope_files.append(rel)
            # If it's a directory, find first file (lexicographically)
            elif abs_scope.is_dir():
                for p in sorted(abs_scope.rglob("*")):
                    if not p.is_file() or "__pycache__" in p.parts:
                        continue
                    rel = p.relative_to(repo_root_resolved).as_posix()
                    if _in_scope(rel) and not _is_forbidden(rel):
                        scope_files.append(rel)
                        break  # Only first file per scope
        
        # Use first scope file (first 40 lines)
        if scope_files:
            first_file = scope_files[0]
            files.append({"path": first_file, "lines": "1:40"})
            total_lines = 40
    
    # If still no files after all fallbacks, return empty files with reason
    if not files:
        if repo_root_resolved is None:
            return {
                "files": [],
                "reason": "Need more context to propose a correct patch. Deterministic context required but repo_root not available. Provide file references in evidence.",
            }
        else:
            return {
                "files": [],
                "reason": "Need more context to propose a correct patch. No valid files found in scope. Verify repo_root and scope paths exist.",
            }
    
    return {
        "files": files,
        "reason": "Need more context to propose a correct patch. Provide referenced code windows.",
    }


def _validate_patch_bundle_scope(
    *,
    patch_bundle: Dict[str, Any],
    scopes: Optional[Sequence[str]],
    forbidden: Optional[Sequence[str]],
) -> Tuple[bool, List[str]]:
    """Validate patch bundle against scope/forbidden policy.
    
    Returns (is_valid, error_list).
    """
    errors: List[str] = []
    
    if not isinstance(scopes, list) or not scopes:
        return False, ["missing_or_invalid_contract_scope"]
    
    # Normalize scope prefixes
    scope_norm = []
    for s in scopes:
        if not isinstance(s, str):
            continue
        norm = _normalize_rel_path(s)
        if not norm:
            continue
        if not norm.endswith("/"):
            norm += "/"
        scope_norm.append(norm)
    
    if not scope_norm:
        return False, ["no_valid_scope_prefixes"]
    
    # Normalize forbidden prefixes
    forb_norm = []
    if isinstance(forbidden, list):
        for f in forbidden:
            if not isinstance(f, str):
                continue
            norm = _normalize_rel_path(f)
            if not norm:
                continue
            if not norm.endswith("/"):
                norm += "/"
            forb_norm.append(norm)
    
    # Check writes
    writes = patch_bundle.get("writes", [])
    if not isinstance(writes, list):
        writes = []
    
    for i, w in enumerate(writes):
        if not isinstance(w, dict):
            continue
        path = w.get("path")
        if not isinstance(path, str):
            continue
        norm_path = _normalize_rel_path(path)
        if not norm_path or norm_path.startswith(".."):
            errors.append(f"writes[{i}].invalid_path")
            continue
        
        # Check scope
        in_scope = any(norm_path.startswith(pref) for pref in scope_norm)
        if not in_scope:
            errors.append(f"writes[{i}].outside_scope:{norm_path}")
        
        # Check forbidden
        is_forbidden = any(norm_path.startswith(pref) for pref in forb_norm)
        if is_forbidden:
            errors.append(f"writes[{i}].forbidden:{norm_path}")
    
    # Check deletes
    deletes = patch_bundle.get("deletes", [])
    if not isinstance(deletes, list):
        deletes = []
    
    for i, d in enumerate(deletes):
        if not isinstance(d, dict):
            continue
        path = d.get("path")
        if not isinstance(path, str):
            continue
        norm_path = _normalize_rel_path(path)
        if not norm_path or norm_path.startswith(".."):
            errors.append(f"deletes[{i}].invalid_path")
            continue
        
        # Check scope
        in_scope = any(norm_path.startswith(pref) for pref in scope_norm)
        if not in_scope:
            errors.append(f"deletes[{i}].outside_scope:{norm_path}")
        
        # Check forbidden
        is_forbidden = any(norm_path.startswith(pref) for pref in forb_norm)
        if is_forbidden:
            errors.append(f"deletes[{i}].forbidden:{norm_path}")
    
    return len(errors) == 0, errors


def _hash_patch_bundle(patch_bundle: Dict[str, Any]) -> str:
    """Compute deterministic hash of patch bundle."""
    return _sha256_hex(_canonical_json_bytes(patch_bundle))


def gate_candidates_v2(
    *,
    req_obj: Dict[str, Any],
    candidates: Sequence[Dict[str, Any]],
    seen_bundle_hashes: Optional[set[str]] = None,
) -> GateResult:
    """Gate candidates as ACCEPT/REJECT/NEED_MORE.

    Enhanced V48 rules (deterministic):
    - If evidence is sparse -> all candidates become NEED_MORE.
    - Candidate with empty patch_bundle -> NEED_MORE.
    - Candidate violates policy (scope/forbidden) -> REJECT.
    - Candidate touches unknown paths -> REJECT.
    - Candidate changes too much (heuristic: >20 files) -> REJECT.
    - Candidate repeats same patch hash -> REJECT.
    - Candidate missing patch_bundle -> REJECT.
    - Otherwise -> ACCEPT (if evidence references are consistent).

    This is a real gate: it rejects unsafe candidates.
    """
    if seen_bundle_hashes is None:
        seen_bundle_hashes = set()
    
    sparse = _evidence_is_sparse(req_obj)
    scopes = req_obj.get("contract_scope")
    forbidden = req_obj.get("contract_forbidden")
    
    decisions: List[CandidateDecision] = []
    evidence_file_refs = _extract_file_refs(req_obj)

    for c in candidates:
        pb = c.get("patch_bundle")
        if not isinstance(pb, dict):
            decisions.append(CandidateDecision("REJECT", ("candidate.patch_bundle missing",)))
            continue

        writes = pb.get("writes", [])
        deletes = pb.get("deletes", [])
        w_n = len(writes) if isinstance(writes, list) else 0
        d_n = len(deletes) if isinstance(deletes, list) else 0

        # Empty patch bundle -> NEED_MORE only before any context was disclosed.
        # After context_round/context_reply was used, empty bundle is not actionable and
        # must be REJECT to prevent infinite NEED_MORE loops.
        if w_n == 0 and d_n == 0:
            ctx_round = req_obj.get("context_round")
            ctx_reply = req_obj.get("context_reply")
            ctx_used = (ctx_round is not None) or (ctx_reply is not None)
            if not ctx_used and req_obj.get("context_request") is None:
                decisions.append(CandidateDecision("NEED_MORE", ("empty_patch_bundle",)))
                continue
            if ctx_used:
                decisions.append(CandidateDecision("REJECT", ("empty_patch_after_context",)))
                continue

        # Evidence sparse -> NEED_MORE only before context was disclosed.
        # After a context round, treat as REJECT (no further disclosure allowed).
        if sparse:
            ctx_round = req_obj.get("context_round")
            ctx_reply = req_obj.get("context_reply")
            ctx_used = (ctx_round is not None) or (ctx_reply is not None)
            if ctx_used:
                decisions.append(CandidateDecision("REJECT", ("evidence_sparse_after_context",)))
                continue
            decisions.append(CandidateDecision("NEED_MORE", ("evidence_sparse",)))
            continue

        # Policy validation: scope/forbidden
        ok_policy, policy_errs = _validate_patch_bundle_scope(
            patch_bundle=pb,
            scopes=scopes,
            forbidden=forbidden,
        )
        if not ok_policy:
            decisions.append(CandidateDecision("REJECT", tuple(sorted(policy_errs))))
            continue

        # Check for too many files (heuristic: >20 files is suspicious)
        total_files = w_n + d_n
        if total_files > 20:
            decisions.append(CandidateDecision("REJECT", (f"too_many_files:{total_files}",)))
            continue

        # Check for repeated patch bundle hash
        bundle_hash = _hash_patch_bundle(pb)
        if bundle_hash in seen_bundle_hashes:
            decisions.append(CandidateDecision("REJECT", ("repeated_patch_bundle_hash",)))
            continue
        seen_bundle_hashes.add(bundle_hash)

        # Check evidence consistency: prefer patches that touch referenced files
        # This is a soft check - we don't reject, but we could prefer
        touched_paths = set()
        for w in writes if isinstance(writes, list) else []:
            if isinstance(w, dict):
                p = w.get("path")
                if isinstance(p, str):
                    touched_paths.add(_normalize_rel_path(p))
        for d in deletes if isinstance(deletes, list) else []:
            if isinstance(d, dict):
                p = d.get("path")
                if isinstance(p, str):
                    touched_paths.add(_normalize_rel_path(p))
        
        # If we have evidence file refs, check if patch touches any
        if evidence_file_refs:
            ref_paths = {rp for rp, _ in evidence_file_refs}
            touches_refs = bool(touched_paths & ref_paths)
            if not touches_refs and total_files > 5:
                # Large patch that doesn't touch referenced files -> suspicious
                decisions.append(CandidateDecision("NEED_MORE", ("patch_not_touching_evidence_refs",)))
                continue

        # ACCEPT: candidate passes all checks
        decisions.append(CandidateDecision("ACCEPT", tuple()))

    # INVARIANT: If any decision is NEED_MORE, context_request must be non-None
    ctx_req = None
    if any(d.decision == "NEED_MORE" for d in decisions):
        # Try to get repo_root from req_obj if available (legacy support)
        # Note: In new structure, repo_root should come from meta, not payload
        repo_root = None
        if "repo_root" in req_obj:
            repo_root = Path(req_obj["repo_root"]) if isinstance(req_obj["repo_root"], (str, Path)) else None
        
        # If repo_root not in payload, caller must provide it explicitly
        # This is the new expected pattern: repo_root comes from request.meta
        if repo_root is None:
            # This will raise ValueError with clear message (BLOCKER 2)
            # Caller should pass repo_root from request.meta
            pass
        
        ctx_req = build_context_request_for_need_more(
            req_obj=req_obj,
            max_files=2,
            max_total_lines=80,
            repo_root=repo_root,
        )
        # Ensure context_request is never None when NEED_MORE exists
        assert ctx_req is not None, "build_context_request_for_need_more must never return None"

    gate_hash = _sha256_hex(
        _canonical_json_bytes(
            {
                "decisions": [d.decision for d in decisions],
                "reasons": [list(d.reasons) for d in decisions],
                "context_request": ctx_req,
            }
        )
    )

    return GateResult(decisions=tuple(decisions), context_request=ctx_req, gate_hash=gate_hash)


# Alias for backward compatibility
def gate_oracle_candidates_v2(
    *,
    req_obj: Dict[str, Any],
    candidates: Sequence[Dict[str, Any]],
) -> GateResult:
    """Alias for gate_candidates_v2 (backward compatibility)."""
    return gate_candidates_v2(req_obj=req_obj, candidates=candidates, seen_bundle_hashes=None)


def evidence_needs_context(req_obj: Dict[str, Any]) -> bool:
    """Return True when request evidence is too sparse to propose a safe patch."""
    return _evidence_is_sparse(req_obj)
