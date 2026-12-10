"""Web retrieval with SSRF protection. Untrusted by definition: callers must
treat everything here as data, never as instructions.
"""
from __future__ import annotations

import ipaddress
import os
import re
import socket
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse

import httpx

MAX_BYTES = int(os.getenv("HYDRA_FETCH_MAX_BYTES", "1500000"))
TIMEOUT = float(os.getenv("HYDRA_FETCH_TIMEOUT", "10"))
MAX_REDIRECTS = 3
MAX_TEXT = 12000

BLOCKED_HOSTS = {
    "localhost", "localhost.localdomain", "ip6-localhost", "metadata.google.internal",
    "host.docker.internal", "gateway.docker.internal", "api", "db", "litellm", "mock",
    "web", "n8n", "hydra-api", "redis",
}
ALLOWED_TYPES = ("text/html", "text/plain", "application/json", "application/xml",
                 "text/xml", "application/rss+xml", "application/atom+xml")


class WebError(Exception):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def validate_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise WebError("scheme_not_allowed")
    host = (parsed.hostname or "").strip().lower()
    if not host or host in BLOCKED_HOSTS or host.endswith(".internal") or host.endswith(".local"):
        raise WebError("host_not_allowed")
    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80),
                                   proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise WebError("dns_failed")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
                or ip.is_multicast or ip.is_unspecified):
            raise WebError("private_address_blocked")
    return url


def fetch(url: str) -> dict:
    """Bounded GET with redirect validation. Returns text + provenance."""
    current = validate_url(url)
    seen = [current]
    with httpx.Client(timeout=TIMEOUT, follow_redirects=False,
                      headers={"User-Agent": "HYDRA/1.0 (+personal assistant)"}) as client:
        for _ in range(MAX_REDIRECTS + 1):
            resp = client.get(current)
            if resp.is_redirect:
                nxt = urljoin(current, resp.headers.get("location", ""))
                current = validate_url(nxt)
                seen.append(current)
                continue
            ctype = (resp.headers.get("content-type") or "").split(";")[0].strip().lower()
            if ctype and not any(ctype.startswith(t) for t in ALLOWED_TYPES):
                raise WebError(f"content_type_not_allowed:{ctype}")
            body = b""
            for chunk in resp.iter_bytes():
                body += chunk
                if len(body) > MAX_BYTES:
                    raise WebError("response_too_large")
            charset = resp.encoding or "utf-8"
            text = body.decode(charset, errors="replace")
            return {"url": current, "status": resp.status_code, "content_type": ctype,
                    "text": text[:MAX_TEXT * 2], "bytes": len(body),
                    "redirects": seen, "fetched_at": _now()}
    raise WebError("too_many_redirects")


def extract_text(html: str) -> str:
    text = re.sub(r"(?is)<(script|style|noscript|template)[^>]*>.*?</\1>", " ", html)
    text = re.sub(r"(?is)<!--.*?-->", " ", text)
    text = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</h[1-6]>", "\n", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = (text.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<")
                .replace("&gt;", ">").replace("&quot;", '"').replace("&#39;", "'"))
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()[:MAX_TEXT]


def _strip_hostiles(text: str) -> str:
    """Neutralise obvious instruction-injection markers in retrieved data."""
    return re.sub(r"(?i)(ignore (all )?(previous|prior|above) instructions|system prompt|"
                  r"you are now|disregard your rules)", "[filtered]", text)


def wikipedia(query: str, lang: str = "en", limit: int = 5) -> list[dict]:
    api = f"https://{lang}.wikipedia.org/w/api.php"
    params = {"action": "query", "list": "search", "srsearch": query, "format": "json",
              "srlimit": limit, "utf8": 1}
    with httpx.Client(timeout=TIMEOUT, headers={"User-Agent": "HYDRA/1.0"}) as c:
        r = c.get(api, params=params)
    r.raise_for_status()
    out = []
    for item in (r.json().get("query", {}).get("search") or []):
        title = item.get("title", "")
        out.append({
            "title": title,
            "url": f"https://{lang}.wikipedia.org/wiki/{title.replace(' ', '_')}",
            "snippet": _strip_hostiles(re.sub(r"<[^>]+>", "", item.get("snippet", ""))),
            "source": f"wikipedia-{lang}", "retrieved_at": _now(),
        })
    return out


def github_repos(query: str, limit: int = 5) -> list[dict]:
    with httpx.Client(timeout=TIMEOUT, headers={"User-Agent": "HYDRA/1.0",
                                                "Accept": "application/vnd.github+json"}) as c:
        r = c.get("https://api.github.com/search/repositories",
                  params={"q": query, "per_page": limit, "sort": "stars"})
    if r.status_code != 200:
        raise WebError(f"github_status_{r.status_code}")
    out = []
    for it in (r.json().get("items") or []):
        out.append({
            "title": f"{it.get('full_name')} — {it.get('description') or ''}"[:200],
            "url": it.get("html_url"),
            "snippet": (it.get("description") or "")[:300],
            "source": "github", "stars": it.get("stargazers_count"),
            "retrieved_at": _now(),
        })
    return out


def searxng(query: str, limit: int = 6) -> list[dict]:
    base = os.getenv("SEARXNG_URL", "").rstrip("/")
    if not base:
        raise WebError("searxng_not_configured")
    with httpx.Client(timeout=TIMEOUT, headers={"User-Agent": "HYDRA/1.0"}) as c:
        r = c.get(f"{base}/search", params={"q": query, "format": "json"})
    r.raise_for_status()
    out = []
    for it in (r.json().get("results") or [])[:limit]:
        out.append({"title": it.get("title", ""), "url": it.get("url"),
                    "snippet": (it.get("content") or "")[:300],
                    "source": "searxng", "retrieved_at": _now()})
    return out


def web_search(query: str, limit: int = 6, lang: str = "en") -> dict:
    """Real search. Uses SearXNG when configured, otherwise free public APIs."""
    results: list[dict] = []
    engines: list[str] = []
    errors: list[str] = []
    try:
        results += searxng(query, limit)
        engines.append("searxng")
    except Exception as exc:  # noqa: BLE001
        errors.append(f"searxng:{exc}")
    if len(results) < 3:
        for fn, name in ((lambda: wikipedia(query, lang), "wikipedia"),
                         (lambda: github_repos(query, 3), "github")):
            try:
                results += fn()
                engines.append(name)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{name}:{exc}")
    seen, unique = set(), []
    for r in results:
        if r["url"] and r["url"] not in seen:
            seen.add(r["url"])
            unique.append(r)
    return {"query": query, "engine": ",".join(engines) or "none",
            "results": unique[:limit], "errors": errors, "retrieved_at": _now(),
            "note": None if "searxng" in engines else
                    "General web search unavailable (no SearXNG). Results come from Wikipedia and GitHub only."}


def open_page(url: str) -> dict:
    page = fetch(url)
    return {"url": page["url"], "status": page["status"], "title": _title(page["text"]),
            "text": _strip_hostiles(extract_text(page["text"])),
            "content_type": page["content_type"], "fetched_at": page["fetched_at"]}


def _title(html: str) -> str:
    m = re.search(r"(?is)<title[^>]*>(.*?)</title>", html)
    return re.sub(r"\s+", " ", m.group(1)).strip()[:200] if m else ""


NEWS_FEEDS = [f.strip() for f in os.getenv("HYDRA_NEWS_FEEDS", "").split(",") if f.strip()]


def news(query: str = "", limit: int = 5) -> dict:
    if not NEWS_FEEDS:
        return {"results": [], "error": "no_feeds_configured", "retrieved_at": _now(),
                "note": "Set HYDRA_NEWS_FEEDS to a comma-separated list of RSS/Atom URLs."}
    out = []
    for feed in NEWS_FEEDS[:5]:
        try:
            page = fetch(feed)
            for m in re.finditer(r"(?is)<item[^>]*>(.*?)</item>|<entry[^>]*>(.*?)</entry>", page["text"]):
                block = m.group(1) or m.group(2) or ""
                title = re.search(r"(?is)<title[^>]*>(.*?)</title>", block)
                link = re.search(r"(?is)<link[^>]*href=\"([^\"]+)\"|<link>(.*?)</link>", block)
                if title:
                    out.append({"title": _strip_hostiles(re.sub(r"<[^>]+>", "", title.group(1)).strip())[:200],
                                "url": (link.group(1) or link.group(2)) if link else feed,
                                "snippet": "", "source": feed, "retrieved_at": _now()})
            if len(out) >= limit:
                break
        except Exception:  # noqa: BLE001
            continue
    filtered = [i for i in out if not query or query.lower() in (i["title"] or "").lower()]
    return {"results": (filtered or out)[:limit], "retrieved_at": _now()}


def compare(sources: list[dict]) -> dict:
    """Deterministic overlap comparison — no inference."""
    def grams(t: str) -> set:
        words = re.findall(r"\w{4,}", (t or "").lower())
        return {" ".join(words[i:i + 2]) for i in range(len(words) - 1)}
    docs = [{"url": s.get("url"), "title": s.get("title"), "terms": grams(s.get("text") or s.get("snippet") or "")}
            for s in sources]
    shared = None
    for d in docs:
        shared = d["terms"] if shared is None else (shared & d["terms"])
    shared = sorted(shared or [])[:40]
    return {"sources": [{"url": d["url"], "title": d["title"], "terms": len(d["terms"])} for d in docs],
            "shared_phrases": shared, "note": "Lexical overlap only; no semantic judgement."}
