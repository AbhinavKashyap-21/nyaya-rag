from __future__ import annotations

import asyncio
import re
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

import httpx

T = TypeVar("T")

TRANSIENT_STATUS_CODES = {429, 503}
_RETRY_SECONDS_RE = re.compile(r"retry\s+in\s+(\d+(?:\.\d+)?)\s*s", re.IGNORECASE)


def is_transient_llm_error(exc: Exception) -> bool:
    """Returns True for rate-limit (429) or transient service unavailable (503) errors."""
    for attr in ("status_code", "code"):
        val = getattr(exc, attr, None)
        if isinstance(val, int) and val in TRANSIENT_STATUS_CODES:
            return True

    msg = str(exc).upper()
    return any(
        marker in msg
        for marker in ("429", "503", "RESOURCE_EXHAUSTED", "UNAVAILABLE", "TOO MANY REQUESTS")
    )


def extract_retry_delay_seconds(exc: Exception, default_delay: float) -> float:
    """Extracts server-suggested retry delay (capped at 20s) when present."""
    match = _RETRY_SECONDS_RE.search(str(exc))
    if match is not None:
        suggested = float(match.group(1)) + 0.5
        return max(default_delay, min(suggested, 20.0))
    return default_delay


async def run_with_timeout_and_retry(
    operation: Callable[[], Awaitable[T]],
    *,
    timeout_seconds: float,
    max_retries: int = 2,
    base_delay_seconds: float = 0.5,
) -> T:
    """Executes an async operation with per-attempt timeout and exponential backoff on 429/503."""
    attempt = 0
    while True:
        try:
            return await asyncio.wait_for(operation(), timeout=timeout_seconds)
        except Exception as exc:
            if attempt >= max_retries or not is_transient_llm_error(exc):
                raise
            backoff = base_delay_seconds * (2**attempt)
            delay = extract_retry_delay_seconds(exc, backoff)
            attempt += 1
            await asyncio.sleep(delay)


async def is_ollama_available(
    base_url: str = "http://localhost:11434",
    timeout_seconds: float = 2.0,
) -> bool:
    """Returns True if an Ollama server responds with HTTP 200 on /api/tags."""
    url = f"{base_url.rstrip('/')}/api/tags"
    try:
        async with httpx.AsyncClient(timeout=timeout_seconds) as client:
            resp = await client.get(url)
            return resp.status_code == 200
    except (httpx.HTTPError, OSError):
        return False


async def call_ollama_chat(
    *,
    base_url: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    timeout_seconds: float = 25.0,
    num_ctx: int = 4096,
    json_mode: bool = False,
    schema: dict[str, Any] | None = None,
) -> str:
    """Calls Ollama's /api/chat endpoint with bounded timeout and deterministic options."""
    url = f"{base_url.rstrip('/')}/api/chat"
    payload: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "stream": False,
        "options": {
            "temperature": 0.0,
            "num_ctx": num_ctx,
        },
    }
    if schema is not None:
        payload["format"] = schema
    elif json_mode:
        payload["format"] = "json"

    async with httpx.AsyncClient(timeout=timeout_seconds) as client:
        resp = await client.post(url, json=payload)
        resp.raise_for_status()
        data = resp.json()

    if not isinstance(data, dict):
        return ""
    message = data.get("message")
    if not isinstance(message, dict):
        return ""
    content = message.get("content")
    return content.strip() if isinstance(content, str) else ""


async def call_nvidia_chat(
    *,
    api_key: str,
    base_url: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    timeout_seconds: float = 30.0,
    max_tokens: int = 1200,
) -> str:
    """Calls NVIDIA NIM's OpenAI-compatible /chat/completions endpoint."""
    url = f"{base_url.rstrip('/')}/chat/completions"
    clean_key = api_key.strip().strip('"').strip("'")
    headers = {
        "Authorization": f"Bearer {clean_key}",
        "Content-Type": "application/json",
    }
    payload: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.0,
        "max_tokens": max_tokens,
    }
    if any(name in model.lower() for name in ("qwen", "nemotron")):
        payload["chat_template_kwargs"] = {"enable_thinking": False}
    async with httpx.AsyncClient(timeout=timeout_seconds) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()

    if not isinstance(data, dict):
        return ""
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        return ""
    first = choices[0]
    if not isinstance(first, dict):
        return ""
    message = first.get("message")
    if not isinstance(message, dict):
        return ""
    content = message.get("content")
    return content.strip() if isinstance(content, str) else ""
