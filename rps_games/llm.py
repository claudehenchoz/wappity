"""DeepSeek chat-completions client returning JSON validated against a Pydantic model."""

from __future__ import annotations

import json
import os
import time
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

URL = "https://api.deepseek.com/chat/completions"
DEFAULT_MODEL = "deepseek-flash"  # DeepSeek-V4.1-Flash
EFFORTS = ["low", "high", "max"]

T = TypeVar("T", bound=BaseModel)

_http = httpx.Client(timeout=httpx.Timeout(600, connect=20))


def _system(system: str, out: type[BaseModel]) -> str:
    schema = json.dumps(out.model_json_schema(), ensure_ascii=False)
    return f"{system}\n\nReply with a single json object that matches this JSON schema, and nothing else:\n{schema}"


def parse_json(model: str, effort: str, system: str, user: str, out: type[T], max_tokens: int = 32000, attempts: int = 3) -> T:
    key = os.environ.get("DEEPSEEK_API_KEY")
    if not key:
        raise RuntimeError("DEEPSEEK_API_KEY is not set")
    body = {
        "model": model,
        "messages": [{"role": "system", "content": _system(system, out)}, {"role": "user", "content": user}],
        "response_format": {"type": "json_object"},
        "reasoning_effort": effort,
        "max_tokens": max_tokens,
    }
    last: Exception | None = None
    for i in range(attempts):
        if i:
            time.sleep(5 * i)
        try:
            r = _http.post(URL, json=body, headers={"Authorization": f"Bearer {key}"})
        except httpx.TransportError as e:
            last = e
            continue
        if r.status_code == 429 or r.status_code >= 500:
            last = RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
            continue
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:500]}")
        choice = r.json()["choices"][0]
        if choice.get("finish_reason") == "length":
            raise RuntimeError("hit max_tokens; lower --batch-chars")
        try:
            return out.model_validate_json(choice["message"]["content"] or "")
        except ValidationError as e:
            last = e
    raise RuntimeError(f"failed after {attempts} attempts: {last}")
