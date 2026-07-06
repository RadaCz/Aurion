"""HTTP helpers for tests.

Goals:
- Unify request encoding/decoding in API tests.
- Use canonical JSON encoding for request bodies.
- Return response headers lowercased for easy assertions.

This module is intentionally small and deterministic.
"""

from __future__ import annotations

import http.client
import json
from urllib.parse import urlsplit
from typing import Any, Mapping, Optional, Tuple

from aurion_core.canonical_json import canonical_dumps


def http_request(
    host: str,
    port: int,
    method: str,
    path: str,
    *,
    body: Optional[Mapping[str, Any]] = None,
    headers: Optional[Mapping[str, str]] = None,
    timeout_seconds: int = 5,
) -> Tuple[int, bytes, dict[str, str]]:
    """Perform an HTTP request and return (status, raw_body, headers_lower).

    - If body is provided, it is encoded as canonical JSON bytes.
    - Response headers are normalized to lower-case keys.
    """
    # Localhost server threads can have short startup races. We retry deterministically
    # without sleeping.
    last_err: Exception | None = None
    for _ in range(80):
        conn = http.client.HTTPConnection(host, port, timeout=timeout_seconds)
        try:
            data: Optional[bytes] = None
            h: dict[str, str] = {}
            if headers:
                for k, v in headers.items():
                    h[str(k)] = str(v)
            if body is not None:
                data = canonical_dumps(dict(body)).encode("utf-8")
                if "Content-Type" not in h and "content-type" not in (k.lower() for k in h.keys()):
                    h["Content-Type"] = "application/json"
            conn.request(method, path, body=data, headers=h)
            resp = conn.getresponse()
            raw = resp.read()
            hdrs = {str(k).lower(): str(v) for k, v in resp.getheaders()}
            return int(resp.status), raw, hdrs
        except (OSError, http.client.HTTPException, TimeoutError) as e:
            last_err = e
            continue
        finally:
            conn.close()
    raise AssertionError(f"Server not ready for http_request to {host}:{port}{path!r}; last_err={last_err!r}")


def http_json(
    host: str,
    port: int,
    method: str,
    path: str,
    *,
    body: Optional[Mapping[str, Any]] = None,
    headers: Optional[Mapping[str, str]] = None,
    timeout_seconds: int = 5,
) -> Tuple[int, Any, dict[str, str]]:
    """HTTP request with JSON decode attempt.

    Returns (status, obj, headers_lower).
    If response is not JSON, obj is a decoded string (utf-8 with replacement).
    """
    st, raw, hdrs = http_request(
        host,
        port,
        method,
        path,
        body=body,
        headers=headers,
        timeout_seconds=timeout_seconds,
    )
    try:
        obj = json.loads(raw.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        obj = raw.decode("utf-8", errors="replace")
    return st, obj, hdrs


def http_text(
    host: str,
    port: int,
    method: str,
    path: str,
    *,
    headers: Optional[Mapping[str, str]] = None,
    timeout_seconds: int = 5,
) -> Tuple[int, str, dict[str, str]]:
    """HTTP request returning decoded text body."""
    st, raw, hdrs = http_request(
        host,
        port,
        method,
        path,
        body=None,
        headers=headers,
        timeout_seconds=timeout_seconds,
    )
    return st, raw.decode("utf-8", errors="replace"), hdrs



def http_json_url(
    url: str,
    method: str,
    *,
    body: Optional[Mapping[str, Any]] = None,
    headers: Optional[Mapping[str, str]] = None,
    timeout_seconds: int = 5,
    max_attempts: int = 80,
):
    # URL-based convenience wrapper around http_json.
    # Retries are only for localhost test-server startup races.
    u = urlsplit(url)
    if not u.hostname or not u.port:
        raise ValueError(f"URL must include host and port: {url!r}")
    host = u.hostname
    port = int(u.port)
    path = u.path or "/"
    if u.query:
        path = f"{path}?{u.query}"

    last_err: Exception | None = None
    for _ in range(int(max_attempts)):
        try:
            return http_json(host, port, method, path, body=body, headers=headers, timeout_seconds=timeout_seconds)
        except (OSError, http.client.HTTPException, TimeoutError) as e:
            last_err = e
            continue
    raise AssertionError(f"Server not ready for {url!r}; last_err={last_err!r}")


def http_text_url(
    url: str,
    method: str,
    *,
    headers: Optional[Mapping[str, str]] = None,
    timeout_seconds: int = 5,
    max_attempts: int = 80,
):
    u = urlsplit(url)
    if not u.hostname or not u.port:
        raise ValueError(f"URL must include host and port: {url!r}")
    host = u.hostname
    port = int(u.port)
    path = u.path or "/"
    if u.query:
        path = f"{path}?{u.query}"

    last_err: Exception | None = None
    for _ in range(int(max_attempts)):
        try:
            return http_text(host, port, method, path, headers=headers, timeout_seconds=timeout_seconds)
        except (OSError, http.client.HTTPException, TimeoutError) as e:
            last_err = e
            continue
    raise AssertionError(f"Server not ready for {url!r}; last_err={last_err!r}")
