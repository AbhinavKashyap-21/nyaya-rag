from __future__ import annotations

import math
import re
import secrets
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

_UNIT_SECONDS: dict[str, int] = {
    "s": 1,
    "sec": 1,
    "second": 1,
    "seconds": 1,
    "m": 60,
    "min": 60,
    "minute": 60,
    "minutes": 60,
    "h": 3600,
    "hr": 3600,
    "hour": 3600,
    "hours": 3600,
}


def sanitize_user_question(raw: str) -> str:
    """Strips ASCII control characters and normalizes outer whitespace."""
    cleaned = _CONTROL_CHARS_RE.sub("", raw).strip()
    return cleaned


def wrap_retrieved_evidence(chunk_id: str, content: str) -> str:
    """Wraps untrusted PDF-derived chunk text in explicit XML boundaries."""
    safe_content = _CONTROL_CHARS_RE.sub("", content)
    return f'<retrieved_evidence chunk_id="{chunk_id}">\n{safe_content}\n</retrieved_evidence>'


def parse_rate_limit(spec: str) -> tuple[int, int]:
    """Parses rate limit specs like '20/minute' into (max_requests, window_seconds)."""
    parts = spec.strip().lower().split("/", maxsplit=1)
    if len(parts) != 2:
        raise ValueError(f"Invalid rate limit format: {spec!r}. Expected '<count>/<unit>'.")
    count = int(parts[0].strip())
    unit = parts[1].strip()
    if count <= 0 or unit not in _UNIT_SECONDS:
        raise ValueError(f"Invalid rate limit values: {spec!r}.")
    return count, _UNIT_SECONDS[unit]


def extract_client_ip(request: Request) -> str:
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        first_hop = forwarded_for.split(",")[0].strip()
        if first_hop:
            return first_hop
    if request.client is not None and request.client.host:
        return request.client.host
    return "unknown"


class InMemoryRateLimiter:
    """Sliding-window per-IP rate limiter for API endpoints."""

    def __init__(self, max_requests: int = 20, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, client_ip: str) -> tuple[bool, int]:
        """Checks and records a request for `client_ip`. Returns (allowed, retry_after_secs)."""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        bucket = self._hits[client_ip]

        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

        if len(bucket) >= self.max_requests:
            retry_after = max(1, math.ceil(self.window_seconds - (now - bucket[0])))
            return False, retry_after

        bucket.append(now)
        return True, 0


def verify_admin_api_key(request: Request, configured_key: str | None) -> None:
    """Enforces X-Admin-Key header when NYAYA_ADMIN_API_KEY is configured."""
    expected = (configured_key or "").strip()
    if not expected:
        return

    provided = request.headers.get("x-admin-key")
    if not provided:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-Admin-Key header.",
        )

    if not secrets.compare_digest(provided.strip(), expected):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid X-Admin-Key.",
        )
