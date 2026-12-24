"""Fetch an RPS article's comment thread as server-rendered HTML."""

from __future__ import annotations

import json
import re
from pathlib import Path

from curl_cffi import requests

BASE = "https://www.rockpapershotgun.com"
# RPS answers 403 to plain Python HTTP clients, so use desktop Chrome's TLS/HTTP2 fingerprint and
# headers. "chrome" is the newest version curl_cffi knows; don't override its User-Agent.
IMPERSONATE = "chrome"
# Thread ids are short alphanumeric hashids (e.g. "57xy2r"); some happen to be all digits.
THREAD_RE = re.compile(r"/community/thread/([A-Za-z0-9]+)")
PUBLISHED_RE = re.compile(r'"datePublished"\s*:\s*"([^"]+)"')


def client() -> requests.Session:
    return requests.Session(impersonate=IMPERSONATE, timeout=30)


def get_text(http: requests.Session, url: str) -> str:
    r = http.get(url)
    if not r.ok:
        raise RuntimeError(f"HTTP {r.status_code} for {url}")
    return r.text


def article_meta(article_url: str, http: requests.Session) -> tuple[str, str]:
    """Return (thread_id, published ISO timestamp).

    The plain article page carries the JSON-LD publish date; only the ?view=comments page
    carries the comment thread id, so both are fetched.
    """
    base = article_url.split("?")[0]
    p = PUBLISHED_RE.search(get_text(http, base))
    if not p:
        raise RuntimeError(f"No datePublished found on {base}")
    m = THREAD_RE.search(get_text(http, base + "?view=comments"))
    if not m:
        raise RuntimeError(f"No /community/thread/<id> found on {base}?view=comments")
    return m.group(1), p.group(1)


def fetch_thread(article_url: str, cache_dir: Path) -> tuple[str, str, str]:
    """Return (thread_id, published, thread_html). Cached on disk so reruns don't hit RPS."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    slug = article_url.rstrip("/").split("/")[-1].split("?")[0]
    cached = cache_dir / f"{slug}.html"
    meta = cache_dir / f"{slug}.thread"
    if cached.exists() and meta.exists():
        raw = meta.read_text().strip()
        # Older caches stored only the bare thread id.
        m = json.loads(raw) if raw.startswith("{") else {"thread_id": raw, "published": ""}
        if m["published"]:
            return m["thread_id"], m["published"], cached.read_text(encoding="utf-8")

    with client() as http:
        tid, published = article_meta(article_url, http)
        html = get_text(http, f"{BASE}/community/thread/{tid}")

    cached.write_text(html, encoding="utf-8")
    meta.write_text(json.dumps({"thread_id": tid, "published": published}))
    return tid, published, html
