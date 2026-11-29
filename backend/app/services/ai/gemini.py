import base64
import json
import logging
import re
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

import httpx

from ...config import settings

log = logging.getLogger("voice_exchange.ai")
ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class AIUnavailable(Exception):
    pass


def _post(url: str, body: dict, timeout: float) -> dict:
    last_error: Exception | None = None
    for attempt in range(settings.ai_max_retries + 1):
        try:
            r = httpx.post(url, json=body, headers={"x-goog-api-key": settings.gemini_api_key}, timeout=timeout)
            if r.status_code in (429, 500, 502, 503, 504) and attempt < settings.ai_max_retries:
                continue
            r.raise_for_status()
            return _loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
        except httpx.TimeoutException as exc:
            raise AIUnavailable("timeout") from exc
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            last_error = exc
            log.warning("AI call failed (attempt %s): %s", attempt + 1, type(exc).__name__)
    raise AIUnavailable(str(last_error))


def generate_json(prompt: str, images: list[tuple[bytes, str]] | None = None, timeout: float | None = None) -> dict:
    """Call Gemini and return parsed JSON. Raises AIUnavailable on failure so callers can fall back.

    Occasional calls stall for the full timeout, so a duplicate request is sent if the first is slow
    and whichever answers first wins. This keeps voice turns from hanging.
    """
    if not settings.ai_enabled:
        raise AIUnavailable("No AI key configured")

    parts: list[dict] = [{"text": prompt}]
    for data, mime in images or []:
        parts.append({"inline_data": {"mime_type": mime, "data": base64.b64encode(data).decode()}})
    body = {
        "contents": [{"parts": parts}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2},
    }
    url = ENDPOINT.format(model=settings.gemini_model)
    per_call = timeout or settings.ai_timeout_seconds
    hedge_after = settings.ai_hedge_seconds * (3 if images else 1)

    pool = ThreadPoolExecutor(max_workers=2)
    try:
        pending = {pool.submit(_post, url, body, per_call)}
        done, pending = wait(pending, timeout=hedge_after, return_when=FIRST_COMPLETED)
        if not done:
            pending.add(pool.submit(_post, url, body, per_call))
        last: Exception = AIUnavailable("timeout")
        while True:
            for f in done:
                try:
                    return f.result()
                except AIUnavailable as exc:
                    last = exc
            if not pending:
                break
            done, pending = wait(pending, timeout=per_call, return_when=FIRST_COMPLETED)
            if not done:
                break
        raise AIUnavailable(str(last))
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


def _loads(text: str) -> dict:
    text = text.strip()
    fenced = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, re.DOTALL)
    if fenced:
        text = fenced.group(1)
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("AI response was not a JSON object")
    return data
