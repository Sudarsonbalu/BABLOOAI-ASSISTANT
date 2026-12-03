"""SSRF-safe, robots-respecting public web & authorized local document acquisition."""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import re
import socket
from dataclasses import dataclass, field
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, quote, urlencode, urlparse, urlunparse
from urllib.robotparser import RobotFileParser

import httpx

from app.config import get_settings

logger = logging.getLogger("babloo.knowledge.acquisition")

USER_AGENT = "BABLOO-KnowledgeBot/1.0 (+https://localhost/babloo-knowledge)"
_TRACKING_PARAMS = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "fbclid", "gclid"}
_INJECTION_PATTERNS = re.compile(
    r"(ignore\s+previous\s+instructions|system\s*prompt|execute\s+tool|run\s+command|disregard\s+all\s+prior)",
    re.IGNORECASE,
)

# Daily API request budget tracking
_budget_state: dict[str, Any] = {
    "date": datetime.now(timezone.utc).date().isoformat(),
    "requests_today": 0,
}


def get_budget_status() -> dict[str, Any]:
    today = datetime.now(timezone.utc).date().isoformat()
    if _budget_state["date"] != today:
        _budget_state["date"] = today
        _budget_state["requests_today"] = 0
    limit = get_settings().knowledge_daily_request_budget
    return {
        "date": today,
        "requests_today": _budget_state["requests_today"],
        "daily_budget": limit,
        "remaining": max(0, limit - _budget_state["requests_today"]),
    }


def _consume_budget(count: int = 1) -> bool:
    status = get_budget_status()
    if status["remaining"] < count:
        return False
    _budget_state["requests_today"] += count
    return True


def normalize_url(url: str) -> str:
    """Normalize URL for reliable deduplication."""
    parsed = urlparse(url.strip())
    scheme = (parsed.scheme or "https").lower()
    netloc = parsed.netloc.lower()
    path = parsed.path.rstrip("/") or "/"
    query_pairs = [(k, v) for k, v in parse_qsl(parsed.query) if k.lower() not in _TRACKING_PARAMS]
    query = urlencode(sorted(query_pairs))
    return urlunparse((scheme, netloc, path, "", query, ""))


def validate_public_url(url: str) -> tuple[bool, str]:
    """Validate URL scheme and block private/loopback/link-local/reserved IPs (SSRF prevention)."""
    try:
        parsed = urlparse(url.strip())
    except Exception:
        return False, "Malformed URL"
    if parsed.scheme not in ("http", "https"):
        return False, f"Unsupported URL scheme: {parsed.scheme}"
    host = parsed.hostname
    if not host:
        return False, "Missing hostname"
    if host.lower() in ("localhost", "ip6-localhost", "metadata.google.internal"):
        return False, f"Blocked internal host: {host}"

    try:
        ip_obj = ipaddress.ip_address(host)
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        ):
            return False, f"Blocked non-public IP: {host}"
        return True, "ok"
    except ValueError:
        pass

    try:
        infos = socket.getaddrinfo(host, None)
        for info in infos:
            addr = info[4][0]
            ip_obj = ipaddress.ip_address(addr.split("%")[0])
            if (
                ip_obj.is_private
                or ip_obj.is_loopback
                or ip_obj.is_link_local
                or ip_obj.is_multicast
                or ip_obj.is_reserved
                or ip_obj.is_unspecified
            ):
                return False, f"Hostname resolves to blocked IP: {addr}"
    except socket.gaierror:
        return False, f"DNS resolution failed for host: {host}"
    return True, "ok"


class _HTMLTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._skip = False
        self._chunks: list[str] = []
        self.title: str = ""
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in ("script", "style", "noscript", "nav", "footer", "header"):
            self._skip = True
        if t == "title":
            self._in_title = True

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("script", "style", "noscript", "nav", "footer", "header"):
            self._skip = False
        if t == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title and not self.title:
            self.title = data.strip()
        if not self._skip:
            cleaned = data.strip()
            if cleaned:
                self._chunks.append(cleaned)

    def get_text(self) -> str:
        return re.sub(r"\s+", " ", " ".join(self._chunks)).strip()


def sanitize_untrusted_text(text: str, *, max_chars: int = 8000) -> str:
    """Strip prompt-injection phrases and normalize untrusted external text."""
    cleaned = _INJECTION_PATTERNS.sub("[filtered-untrusted-text]", text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:max_chars]


@dataclass
class AcquiredSource:
    title: str
    url: str
    normalized_url: str
    publisher: str
    text: str
    published_at: str | None = None
    source_type: str = "web"  # web|api|local
    metadata: dict[str, Any] = field(default_factory=dict)


async def check_robots_allowed(url: str, client: httpx.AsyncClient) -> bool:
    """Best-effort robots.txt compliance check."""
    parsed = urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    try:
        resp = await client.get(robots_url, timeout=4.0)
        if resp.status_code >= 400:
            return True
        rp = RobotFileParser()
        rp.parse(resp.text.splitlines())
        return rp.can_fetch(USER_AGENT, url)
    except Exception:
        return True


async def fetch_public_document(url: str) -> AcquiredSource | None:
    """Fetch and sanitize a single public URL after SSRF and robots checks."""
    ok, reason = validate_public_url(url)
    if not ok:
        logger.warning("knowledge.ssrf_blocked url=%s reason=%s", url, reason)
        return None
    if not _consume_budget(1):
        logger.warning("knowledge.budget_exhausted")
        return None

    timeout = get_settings().knowledge_fetch_timeout_seconds
    async with httpx.AsyncClient(
        timeout=timeout,
        follow_redirects=False,
        headers={"User-Agent": USER_AGENT},
    ) as client:
        if not await check_robots_allowed(url, client):
            logger.info("knowledge.robots_disallowed url=%s", url)
            return None
        resp = await client.get(url)
        if resp.status_code in (401, 403, 429) or resp.status_code >= 400:
            logger.info("knowledge.fetch_skipped url=%s status=%d", url, resp.status_code)
            return None
        ctype = resp.headers.get("content-type", "").lower()
        if "text/html" in ctype or "application/xhtml" in ctype:
            parser = _HTMLTextExtractor()
            parser.feed(resp.text[:250_000])
            text = sanitize_untrusted_text(parser.get_text())
            title = parser.title or urlparse(url).netloc
        elif "text/plain" in ctype or "application/json" in ctype:
            text = sanitize_untrusted_text(resp.text)
            title = urlparse(url).path.rsplit("/", 1)[-1] or urlparse(url).netloc
        else:
            return None

        if len(text) < 40:
            return None

        return AcquiredSource(
            title=title[:220],
            url=url,
            normalized_url=normalize_url(url),
            publisher=urlparse(url).netloc,
            text=text,
            published_at=resp.headers.get("last-modified"),
            source_type="web",
        )


async def _search_wikipedia(query: str, client: httpx.AsyncClient, limit: int = 2) -> list[AcquiredSource]:
    if not _consume_budget(1):
        return []
    try:
        r = await client.get(
            "https://en.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "list": "search",
                "srsearch": query,
                "srlimit": limit,
                "format": "json",
                "utf8": 1,
            },
        )
        if r.status_code != 200:
            return []
        hits = r.json().get("query", {}).get("search", [])
        results: list[AcquiredSource] = []
        for hit in hits[:limit]:
            title = hit.get("title", "")
            if not title or not _consume_budget(1):
                continue
            slug = quote(title.replace(" ", "_"))
            sum_resp = await client.get(f"https://en.wikipedia.org/api/rest_v1/page/summary/{slug}")
            if sum_resp.status_code != 200:
                continue
            data = sum_resp.json()
            extract = sanitize_untrusted_text(data.get("extract", ""))
            page_url = data.get("content_urls", {}).get("desktop", {}).get("page") or f"https://en.wikipedia.org/wiki/{slug}"
            if len(extract) < 30:
                continue
            results.append(
                AcquiredSource(
                    title=data.get("title", title),
                    url=page_url,
                    normalized_url=normalize_url(page_url),
                    publisher="Wikipedia",
                    text=extract,
                    published_at=data.get("timestamp"),
                    source_type="api",
                )
            )
        return results
    except Exception as exc:
        logger.warning("knowledge.wikipedia_error err=%s", type(exc).__name__)
        return []


async def _search_hackernews_algolia(query: str, client: httpx.AsyncClient, limit: int = 2) -> list[AcquiredSource]:
    if not _consume_budget(1):
        return []
    try:
        r = await client.get(
            "https://hn.algolia.com/api/v1/search",
            params={"query": query, "tags": "story", "hitsPerPage": limit},
        )
        if r.status_code != 200:
            return []
        hits = r.json().get("hits", [])
        out: list[AcquiredSource] = []
        for h in hits[:limit]:
            url = h.get("url")
            title = h.get("title") or ""
            if not url or not title:
                continue
            ok, _ = validate_public_url(url)
            if not ok:
                continue
            snippet = sanitize_untrusted_text(
                f"{title}. Discussed on Hacker News ({h.get('points', 0)} points, {h.get('num_comments', 0)} comments)."
            )
            out.append(
                AcquiredSource(
                    title=title[:220],
                    url=url,
                    normalized_url=normalize_url(url),
                    publisher=urlparse(url).netloc or "HackerNews",
                    text=snippet,
                    published_at=h.get("created_at"),
                    source_type="api",
                )
            )
        return out
    except Exception as exc:
        logger.warning("knowledge.hn_error err=%s", type(exc).__name__)
        return []


async def _search_arxiv(query: str, client: httpx.AsyncClient, limit: int = 2) -> list[AcquiredSource]:
    if not _consume_budget(1):
        return []
    try:
        r = await client.get(
            "https://export.arxiv.org/api/query",
            params={"search_query": f"all:{query}", "start": 0, "max_results": limit},
        )
        if r.status_code != 200:
            return []
        entries = re.findall(r"<entry>(.*?)</entry>", r.text, flags=re.DOTALL)
        out: list[AcquiredSource] = []
        for entry in entries[:limit]:
            t_m = re.search(r"<title>(.*?)</title>", entry, flags=re.DOTALL)
            s_m = re.search(r"<summary>(.*?)</summary>", entry, flags=re.DOTALL)
            id_m = re.search(r"<id>(.*?)</id>", entry, flags=re.DOTALL)
            pub_m = re.search(r"<published>(.*?)</published>", entry, flags=re.DOTALL)
            if not (t_m and s_m and id_m):
                continue
            url = id_m.group(1).strip()
            title = re.sub(r"\s+", " ", t_m.group(1)).strip()
            summary = sanitize_untrusted_text(s_m.group(1))
            if len(summary) < 30:
                continue
            out.append(
                AcquiredSource(
                    title=title[:220],
                    url=url,
                    normalized_url=normalize_url(url),
                    publisher="arXiv",
                    text=summary,
                    published_at=pub_m.group(1).strip() if pub_m else None,
                    source_type="api",
                )
            )
        return out
    except Exception as exc:
        logger.warning("knowledge.arxiv_error err=%s", type(exc).__name__)
        return []


async def search_trusted_sources(query: str, max_results: int | None = None) -> list[AcquiredSource]:
    """Query approved public knowledge providers concurrently within budget."""
    limit = max_results or get_settings().knowledge_max_sources_per_topic
    timeout = get_settings().knowledge_fetch_timeout_seconds
    async with httpx.AsyncClient(timeout=timeout, headers={"User-Agent": USER_AGENT}) as client:
        wiki_task = _search_wikipedia(query, client, limit=2)
        arxiv_task = _search_arxiv(query, client, limit=1)
        hn_task = _search_hackernews_algolia(query, client, limit=1)
        batches = await asyncio.gather(wiki_task, arxiv_task, hn_task, return_exceptions=True)

    combined: list[AcquiredSource] = []
    seen_urls: set[str] = set()
    for batch in batches:
        if isinstance(batch, list):
            for item in batch:
                if item.normalized_url not in seen_urls:
                    seen_urls.add(item.normalized_url)
                    combined.append(item)
    return combined[:limit]


def ingest_authorized_local_document(file_path: str, allowed_roots: list[Path]) -> AcquiredSource | None:
    """Safely read an authorized local text/markdown document within permitted directories."""
    target = Path(file_path).resolve()
    if not any(target.is_relative_to(root.resolve()) for root in allowed_roots):
        raise PermissionError(f"Access denied outside authorized directories: {target}")
    if not target.is_file() or target.suffix.lower() not in (".txt", ".md", ".json", ".csv"):
        return None
    raw = target.read_text(encoding="utf-8", errors="ignore")
    cleaned = sanitize_untrusted_text(raw)
    if not cleaned:
        return None
    local_uri = target.as_uri()
    return AcquiredSource(
        title=target.name,
        url=local_uri,
        normalized_url=normalize_url(local_uri),
        publisher="Local Authorized Document",
        text=cleaned,
        source_type="local",
    )
