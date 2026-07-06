"""OpenAI Oracle client (OPS scope).

This module is intentionally **not** part of truth scope.
It performs network IO and is therefore nondeterministic.

Design goals:
  - Keep all IO in a single place.
  - Produce deterministic *serialization* (sort_keys=True, ensure_ascii=False)
    even though the model response itself is nondeterministic.
  - Never embed secrets in files; uses OPENAI_API_KEY from env.

API:
  - Uses the Responses API and Structured Outputs via `text.format` JSON schema.
    Docs:
      - Responses API: https://platform.openai.com/docs/api-reference/responses
      - Structured outputs: https://platform.openai.com/docs/guides/structured-outputs
"""

from __future__ import annotations

import json
import re
import os
import ssl
import socket
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple


def _json_dumps_ops(obj: Any) -> str:
    """OPS JSON output must be stable and diff-friendly."""

    return json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2)


def _sha256_hex(data: bytes) -> str:
    import hashlib

    return hashlib.sha256(data).hexdigest()


def _canonical_json_bytes(obj: Any) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


@dataclass(frozen=True)
class OracleCallError:
    """Structured error object for oracle call failures."""
    error_type: str  # "HTTPError" | "URLError" | "TimeoutError" | "socket.timeout" | "ValueError" | "RuntimeError"
    error_message: str
    request_hash: str
    http_code: Optional[int] = None  # Only for HTTPError
    stage: str = "call"  # "call" | "parse" | "validate"


@dataclass(frozen=True)
class OracleCallResult:
    request_hash: str
    response_hash: str
    raw_response_text: str
    parsed: Dict[str, Any]
    error: Optional[OracleCallError] = None


def _patch_bundle_schema() -> Dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["writes", "deletes"],
        "properties": {
            "writes": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["path", "content", "encoding"],
                    "properties": {
                        "path": {"type": "string", "_aurion_path_field": True},
                        "content": {"type": "string"},
                        "encoding": {"type": "string", "enum": ["utf-8"]},
                    },
                },
            },
            "deletes": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["path"],
                    "properties": {"path": {"type": "string", "_aurion_path_field": True}},
                },
            },
        },
    }


def _build_oracle_response_schema() -> Dict[str, Any]:
    """JSON Schema for the oracle output.

    Strict Structured Outputs compatible schema:
      - Always returns a non-empty candidates[] list.
      - Each candidate includes patch_bundle + confidence + rationale.
      - Optional context_request is a required-but-nullable field at the root.

    Notes:
      - If the oracle needs more context, it MUST set context_request and may
        return an *empty* patch_bundle (writes=[], deletes=[]). The executor
        will not apply a patch when context_request is present.
    """

    # Strict=true supports only a subset of JSON Schema; avoid combinators.
    # We keep `lines` as a string: "full" or "start:end" (1-indexed, inclusive).
    context_file = {
        "type": "object",
        "additionalProperties": False,
        "required": ["path", "lines"],
        "properties": {
            "path": {"type": "string", "_aurion_path_field": True},
            "lines": {"type": "string", "pattern": r"^(full|[0-9]+:[0-9]+)$"},
        },
    }
    context_request = {
        "type": "object",
        "additionalProperties": False,
        "required": ["files", "reason"],
        "properties": {
            "files": {"type": "array", "items": context_file, "maxItems": 8},
            "reason": {"type": "string"},
        },
    }

    # OpenAI strict schema requirement: each object schema must include `required`
    # containing every key in `properties`. Optional fields must be nullable.
    def _nullable(obj_schema: Dict[str, Any]) -> Dict[str, Any]:
        s = dict(obj_schema)
        t = s.get("type")
        if t == "object":
            s["type"] = ["object", "null"]
        elif t == "array":
            s["type"] = ["array", "null"]
        elif t == "string":
            s["type"] = ["string", "null"]
        elif t == "number":
            s["type"] = ["number", "null"]
        return s

    candidate = {
        "type": "object",
        "additionalProperties": False,
        "required": ["patch_bundle", "confidence", "rationale"],
        "properties": {
            "patch_bundle": _patch_bundle_schema(),
            "confidence": {"type": "number", "minimum": 0.0, "maximum": 1.0},
            "rationale": {"type": "string"},
        },
    }

    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["request_id", "candidates", "context_request"],
        "properties": {
            "request_id": {"type": "string"},
            "candidates": {"type": "array", "items": candidate, "minItems": 1, "maxItems": 5},
            "context_request": _nullable(context_request),
        },
    }


def _regex_union_prefixes(prefixes: list[str]) -> str:
    # Build a safe regex that matches any allowed prefix at the start.
    # Example: prefixes=["aurion_core/","aurion/"] -> r"^(?:aurion_core/|aurion/)"
    esc = []
    for pfx in prefixes:
        if not isinstance(pfx, str):
            continue
        if not pfx:
            continue
        # Normalize to forward slash.
        pfx2 = pfx.replace('\\', '/')
        # Ensure trailing slash.
        if not pfx2.endswith('/'):
            pfx2 += '/'
        esc.append(re.escape(pfx2))
    esc = sorted(set(esc))
    if not esc:
        # Fallback: allow any non-empty path.
        return r"^.+$"
    return r"^(?:" + "|".join(esc) + r")"


def _apply_allowed_path_pattern(schema: dict, pattern: str) -> dict:
    """Recursively apply `pattern` to any {"type":"string"} schema under key 'path'."""
    if not isinstance(schema, dict):
        return schema
    out = dict(schema)
    # If this is a path field schema
    if out.get('type') in ('string', ['string', 'null']) and 'pattern' not in out and out.get('_aurion_path_field'):
        out['pattern'] = pattern
        out.pop('_aurion_path_field', None)
    # Recurse
    for k, v in list(out.items()):
        if isinstance(v, dict):
            out[k] = _apply_allowed_path_pattern(v, pattern)
        elif isinstance(v, list):
            out[k] = [ _apply_allowed_path_pattern(x, pattern) if isinstance(x, dict) else x for x in v ]
    return out
def _extract_output_json(resp_obj: Dict[str, Any]) -> Dict[str, Any]:
    """Extract the structured JSON output.

    The Responses API returns `output` items; for text.format json_schema, the
    assistant output should be available as text. We parse the first output_text.
    """

    # Primary: SDK style: output_text field may be present in some toolings.
    if "output_text" in resp_obj and isinstance(resp_obj["output_text"], str):
        return json.loads(resp_obj["output_text"])

    output = resp_obj.get("output")
    if not isinstance(output, list):
        raise ValueError("Responses API: missing output list")

    texts: list[str] = []
    for item in output:
        if not isinstance(item, dict):
            continue
        # message items typically carry `content`.
        content = item.get("content")
        if not isinstance(content, list):
            continue
        for c in content:
            if not isinstance(c, dict):
                continue
            if c.get("type") == "output_text" and isinstance(c.get("text"), str):
                texts.append(c["text"])

    if not texts:
        raise ValueError("Responses API: no output_text content found")

    # Structured outputs should produce pure JSON in the output_text.
    return json.loads(texts[0])


def call_openai_oracle(*, request_obj: Dict[str, Any], model: str, timeout_seconds: int) -> OracleCallResult:
    """Call OpenAI oracle.

    Inputs:
      - request_obj: oracle request JSON dict
      - model: model id for Responses API
      - timeout_seconds: request timeout in seconds (1-600)

    Output:
      - OracleCallResult containing hashes and parsed object

    Failure modes:
      - Raises ValueError if timeout_seconds is out of range
      - Raises RuntimeError on missing API key
      - Raises urllib.error.HTTPError / URLError on transport issues
      - Raises ValueError on invalid response format
    """
    # TASK 1: Validate timeout_seconds
    if not (1 <= timeout_seconds <= 600):
        raise ValueError(f"timeout_seconds must be between 1 and 600, got {timeout_seconds}")

    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not set in environment")

    # Build deterministic request payload.
    schema = _build_oracle_response_schema()
    allowed_prefixes = []
    cs = request_obj.get("contract_scope")
    if isinstance(cs, list):
        allowed_prefixes = [str(x) for x in cs if isinstance(x, str)]
    pattern = _regex_union_prefixes(allowed_prefixes)
    schema = _apply_allowed_path_pattern(schema, pattern)

    # Check if this is a META item (self-diagnosis mode)
    is_meta_item = request_obj.get("is_meta_item", False)
    
    # FIX B: Check for instruction override (for empty_patch_bundle retry)
    instruction_override = request_obj.get("_oracle_instruction_override")
    
    if is_meta_item:
        # Self-diagnosis mode for META items: analyze why patches cannot be created
        system_msg = (
            "You are an ORACLE in SELF-DIAGNOSIS mode. "
            "You are analyzing why executable patches cannot be created from the evidence. "
            "You MUST NOT propose any patch_bundle (writes=[] and deletes=[]). "
            "Instead, you MUST provide a structured analysis in the rationale field explaining: "
            "1. Why the evidence is insufficient to create executable patches, "
            "2. What specific improvements are needed to the evidence (invariants, expected outputs, examples, scope clarity), "
            "3. How these improvements would enable executable candidates. "
            "Output a single JSON object matching the schema with candidates[] containing one candidate "
            "with empty patch_bundle and detailed rationale. "
            "Do not include any text outside the JSON object."
        )
    else:
        base_msg = (
            "You are an ORACLE. Output a single JSON object matching the schema. "
            "You MUST output candidates[] with at least one candidate. "
            "Allowed file path prefixes are exactly: " + ", ".join(allowed_prefixes) + ". "
            "Every writes[].path and deletes[].path MUST start with one of these prefixes. "
            "You may request additional context via context_request ONLY when context_round is absent or 0. "
            "If context_round==1 (context already provided), context_request MUST be null. "
            "When requesting context, provide an empty patch_bundle with writes=[] and deletes=[]. "
            "Never propose changes outside contract_scope or into contract_forbidden. "
            "Do not include any text outside the JSON object."
        )
        if instruction_override and isinstance(instruction_override, str):
            system_msg = base_msg + "\n\nCRITICAL INSTRUCTION: " + instruction_override
        else:
            system_msg = base_msg

    user_msg = _json_dumps_ops(request_obj)

    payload: Dict[str, Any] = {
        "model": model,
        "store": False,
        "input": [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": user_msg},
        ],
        "text": {
            "format": {
                "type": "json_schema",
                "name": "oracle_patch_bundle",
                "strict": True,
                "schema": schema,
            }
        },
    }

    request_bytes = _canonical_json_bytes(payload)
    request_hash = _sha256_hex(request_bytes)

    req = urllib.request.Request(
        url="https://api.openai.com/v1/responses",
        data=request_bytes,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
    )

    # Use default CA bundle.
    ctx = ssl.create_default_context()

    try:
        with urllib.request.urlopen(req, context=ctx, timeout=timeout_seconds) as resp:
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        # Read body for actionable diagnostics (do NOT include secrets).
        try:
            body = e.read().decode("utf-8", errors="replace")
        except (OSError, UnicodeDecodeError):
            body = ""
        snippet = body[:1200]
        error = OracleCallError(
            error_type="HTTPError",
            error_message=f"OpenAI HTTP {e.code} Bad Request. Body: {snippet[:500]}",
            request_hash=request_hash,
            http_code=e.code,
            stage="call",
        )
        return OracleCallResult(
            request_hash=request_hash,
            response_hash="",
            raw_response_text="",
            parsed={},
            error=error,
        )
    except urllib.error.URLError as e:
        error = OracleCallError(
            error_type="URLError",
            error_message=str(e.reason) if hasattr(e, "reason") else str(e),
            request_hash=request_hash,
            stage="call",
        )
        return OracleCallResult(
            request_hash=request_hash,
            response_hash="",
            raw_response_text="",
            parsed={},
            error=error,
        )
    except (TimeoutError, socket.timeout) as e:
        error = OracleCallError(
            error_type="TimeoutError" if isinstance(e, TimeoutError) else "socket.timeout",
            error_message=f"OpenAI API request timed out after {timeout_seconds} seconds",
            request_hash=request_hash,
            stage="call",
        )
        return OracleCallResult(
            request_hash=request_hash,
            response_hash="",
            raw_response_text="",
            parsed={},
            error=error,
        )

    # Parse response
    try:
        response_hash = _sha256_hex(raw.encode("utf-8"))
        resp_obj = json.loads(raw)
        parsed = _extract_output_json(resp_obj)
    except (json.JSONDecodeError, ValueError) as e:
        error = OracleCallError(
            error_type="ValueError",
            error_message=f"Failed to parse oracle response: {str(e)}",
            request_hash=request_hash,
            stage="parse",
        )
        return OracleCallResult(
            request_hash=request_hash,
            response_hash="",
            raw_response_text=raw[:1000],  # Keep some raw text for debugging
            parsed={},
            error=error,
        )

    # Post-parse validation (semantic requirements). Keep deterministic, fail loud.
    try:
        if not isinstance(parsed, dict):
            raise ValueError("oracle output must be a JSON object")
        if not isinstance(parsed.get("request_id"), str) or not parsed.get("request_id"):
            raise ValueError("oracle output missing request_id")
        cands = parsed.get("candidates")
        if not isinstance(cands, list) or len(cands) < 1:
            raise ValueError("oracle output must include non-empty candidates")
    except ValueError as e:
        error = OracleCallError(
            error_type="ValueError",
            error_message=f"Oracle response validation failed: {str(e)}",
            request_hash=request_hash,
            stage="validate",
        )
        return OracleCallResult(
            request_hash=request_hash,
            response_hash=response_hash,
            raw_response_text=raw,
            parsed=parsed,
            error=error,
        )

    return OracleCallResult(
        request_hash=request_hash,
        response_hash=response_hash,
        raw_response_text=raw,
        parsed=parsed,
        error=None,
    )
