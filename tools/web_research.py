"""Real-Time Multi-Source Web Research & Citation Extractor.

Retrieves live information across multiple independent websites and public
knowledge APIs, validates public URLs, filters for topical relevance, extracts
clean readable content, and returns structured clickable source citations.
"""
from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
import html
import ipaddress
import os
import re
from typing import Any, Dict, List
from urllib.parse import parse_qs, quote, unquote, urlparse
import xml.etree.ElementTree as ET

import httpx

from backend.logging_config import logger
from tools.registry import BaseTool
from tools.schemas import WebResearchInput

PERMITTED_DOMAINS = [
    "docs.python.org",
    "en.wikipedia.org",
    "geeksforgeeks.org",
    "w3schools.com",
    "stackoverflow.com",
    "khanacademy.org",
    "developer.mozilla.org",
    "arxiv.org",
]

_DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}
_API_HEADERS = {"User-Agent": "AIStudentCopilot/2.0 (Educational Research Assistant)"}

_CODING_QUERY_RE = re.compile(
    r"\b(python|javascript|typescript|react|node|java|c\+\+|rust|go|sql|postgres|"
    r"fastapi|django|flask|docker|git|error|exception|api|http|css|html|regex|code|bug|async)\b",
    re.I,
)
_WEBDEV_QUERY_RE = re.compile(
    r"\b(javascript|typescript|react|html|css|http|fetch|dom|browser|web\s+api|cors|sse|mdn|promise)\b",
    re.I,
)
_RESEARCH_QUERY_RE = re.compile(
    r"\b(paper|research|arxiv|study|transformer|attention|rnn|lstm|llm|neural|diffusion|"
    r"theorem|algorithm|benchmark|survey|journal|physics|quantum|biology|deep\s+learning|machine\s+learning)\b",
    re.I,
)
_SEARCH_STOPWORDS = {
    "what", "when", "where", "which", "who", "whom", "whose", "why", "how",
    "are", "is", "was", "were", "the", "a", "an", "and", "or", "for", "of",
    "in", "on", "to", "with", "from", "by", "about", "into", "vs", "versus",
    "compare", "difference", "between", "explain", "describe", "tell", "give",
    "show", "me", "please", "can", "you", "could", "would", "latest", "recent",
    "current", "currently", "today", "new", "features", "feature", "overview",
    "introduction", "details", "detail", "detailed", "search", "online", "web",
    "look", "up", "find", "cite", "sources", "deep", "learning",
    # Filler adverbs & study/exam modifiers that distort search APIs (e.g. Wikipedia)
    "briefly", "brief", "simply", "simple", "shortly", "short", "clearly", "clear",
    "easily", "easy", "concisely", "concise", "quickly", "summary", "summarize",
    "define", "definition", "meaning", "notes", "note", "exam", "mark", "marks",
    "question", "questions", "answer", "answers", "example", "examples",
    "concept", "concepts", "topic", "topics", "understand", "help", "write",
    "using", "used", "work", "works", "does", "do",
}

_CANONICAL_PHRASE_MAP: List[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bquick\s*sort(?:ing)?\b", re.I), "quicksort"),
    (re.compile(r"\bmerge\s*sort(?:ing)?\b", re.I), "mergesort"),
    (re.compile(r"\bbubble\s*sort(?:ing)?\b", re.I), "bubble sort"),
    (re.compile(r"\binsertion\s*sort(?:ing)?\b", re.I), "insertion sort"),
    (re.compile(r"\bselection\s*sort(?:ing)?\b", re.I), "selection sort"),
    (re.compile(r"\bheap\s*sort(?:ing)?\b", re.I), "heapsort"),
    (re.compile(r"\bradix\s*sort(?:ing)?\b", re.I), "radix sort"),
    (re.compile(r"\bcounting\s*sort(?:ing)?\b", re.I), "counting sort"),
    (re.compile(r"\bshell\s*sort(?:ing)?\b", re.I), "shellsort"),
    (re.compile(r"\bbinary\s*searching\b", re.I), "binary search"),
    (re.compile(r"\blinear\s*searching\b", re.I), "linear search"),
    (re.compile(r"\btopological\s*sorting\b", re.I), "topological sorting"),
    (re.compile(r"\bdepth\s*first\s*search\b", re.I), "depth-first search"),
    (re.compile(r"\bbreadth\s*first\s*search\b", re.I), "breadth-first search"),
]


def _canonicalize_query(query: str) -> str:
    """Normalizes common CS/academic phrasing variants like 'quick sorting' -> 'quicksort'."""
    out = (query or "").strip()
    for pat, repl in _CANONICAL_PHRASE_MAP:
        out = pat.sub(repl, out)
    return out


def is_safe_public_url(url: str) -> bool:
    """Allows only public http/https URLs and blocks loopback/private metadata endpoints."""
    try:
        parsed = urlparse((url or "").strip())
        if parsed.scheme.lower() not in ("http", "https"):
            return False
        host = (parsed.hostname or "").strip().lower()
        if not host or host in ("localhost", "ip6-localhost") or host.endswith(".local"):
            return False
        try:
            ip = ipaddress.ip_address(host)
            if (
                ip.is_private
                or ip.is_loopback
                or ip.is_link_local
                or ip.is_multicast
                or ip.is_reserved
                or ip.is_unspecified
            ):
                return False
        except ValueError:
            pass
        return True
    except Exception:
        return False


def extract_domain(url: str) -> str:
    """Extracts clean domain without leading www."""
    try:
        host = (urlparse(url).hostname or "").lower()
        return host[4:] if host.startswith("www.") else host
    except Exception:
        return ""


def _extract_keywords(query: str, max_terms: int = 5) -> List[str]:
    """Extracts focused non-stopword search tokens preserving versions like 3.13 or 19."""
    canon = _canonicalize_query(query)
    tokens = re.findall(r"[A-Za-z0-9][A-Za-z0-9_.+-]*", canon)
    kept: List[str] = []
    seen = set()
    for tok in tokens:
        low = tok.lower()
        if low in _SEARCH_STOPWORDS or len(low) < 2:
            continue
        if low not in seen:
            seen.add(low)
            kept.append(tok)
        if len(kept) >= max_terms:
            break
    if not kept:
        kept = [t for t in tokens if len(t) >= 2][:max_terms]
    return kept


def _unwrap_redirect_url(url: str) -> str:
    """Decodes Bing ck/a or DuckDuckGo uddg redirect wrappers into direct target URLs."""
    clean = (url or "").strip()
    if not clean:
        return ""
    try:
        parsed = urlparse(clean)
        host = (parsed.hostname or "").lower()
        qs = parse_qs(parsed.query)
        if "duckduckgo.com" in host and "uddg" in qs and qs["uddg"]:
            return unquote(qs["uddg"][0])
        if "bing.com" in host and parsed.path.startswith("/ck/a") and "u" in qs and qs["u"]:
            raw_u = qs["u"][0]
            if raw_u.startswith("a1"):
                b64 = raw_u[2:]
                padding = "=" * (-len(b64) % 4)
                decoded = base64.urlsafe_b64decode(b64 + padding).decode("utf-8", errors="ignore")
                if decoded.startswith(("http://", "https://")):
                    return decoded
    except Exception:
        pass
    return clean


def _clean_html_to_text(raw_html: str, max_chars: int = 1600) -> str:
    """Strips boilerplate tags/scripts/styles and collapses HTML into readable plain text."""
    if not raw_html:
        return ""
    text = re.sub(
        r"<(script|style|noscript|svg|nav|footer|header|aside|form)[^>]*>[\s\S]*?</\1>",
        " ",
        raw_html,
        flags=re.I,
    )
    text = re.sub(r"<(br|p|div|li|h[1-6]|tr)[^>]*>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines()]
    kept = [ln for ln in lines if len(ln) >= 28]
    joined = "\n".join(kept) if kept else re.sub(r"\s+", " ", " ".join(lines)).strip()
    if len(joined) > max_chars:
        joined = joined[:max_chars].rsplit(" ", 1)[0] + "..."
    return joined.strip()


def _token_matches_word(token: str, text_lower: str) -> bool:
    """Checks strict word-boundary match (plus spacing variant for *sort compounds)."""
    t_low = token.lower()
    if re.search(rf"(?<![a-z0-9]){re.escape(t_low)}(?![a-z0-9])", text_lower):
        return True
    if t_low.endswith("sort") and len(t_low) >= 8:
        spaced = f"{t_low[:-4]} sort"
        if re.search(rf"(?<![a-z0-9]){re.escape(spaced)}(?![a-z0-9])", text_lower):
            return True
    if "-" in t_low:
        parts = [p for p in t_low.split("-") if len(p) >= 2]
        if parts and all(re.search(rf"(?<![a-z0-9]){re.escape(p)}(?![a-z0-9])", text_lower) for p in parts):
            return True
    return False


def _relevance_score(keywords: List[str], item: Dict[str, str]) -> int:
    """Weighted word-boundary relevance score prioritizing title/URL over incidental body words.

    Returns 0 if no keyword appears in title/URL AND body match is too weak, eliminating
    false positives such as 'quick' matching 'quickly' in unrelated Wikipedia articles.
    """
    if not keywords:
        return 1
    title_low = str(item.get("title") or "").lower()
    url_low = str(item.get("url") or "").lower().replace("_", " ").replace("-", " ")
    body_low = " ".join(str(item.get(k) or "") for k in ("snippet", "content")).lower()

    title_hits = sum(1 for kw in keywords if _token_matches_word(kw, title_low))
    url_hits = sum(1 for kw in keywords if _token_matches_word(kw, url_low))
    body_hits = sum(1 for kw in keywords if _token_matches_word(kw, body_low))

    if title_hits == 0 and url_hits == 0:
        # Require strong body match (all keywords for short queries, or >=2 keywords)
        if body_hits < min(len(keywords), 2) or (len(keywords) == 1 and body_hits == 0):
            return 0
        # For single-keyword queries like 'quicksort', demand exact title/URL match
        if len(keywords) == 1:
            return 0

    phrase = " ".join(k.lower() for k in keywords)
    phrase_bonus = 10 if (len(keywords) >= 1 and phrase in title_low) else 0
    return phrase_bonus + (title_hits * 6) + (url_hits * 3) + body_hits


def _search_langsearch(query: str, max_results: int = 4) -> List[Dict[str, str]]:
    """Queries LangSearch Web Search API using LANGSEARCH_API_KEY (or sk- WEB_SEARCH_API_KEY)."""
    api_key = (os.getenv("LANGSEARCH_API_KEY") or "").strip()
    if not api_key:
        fallback_key = (os.getenv("WEB_SEARCH_API_KEY") or "").strip()
        if fallback_key.startswith("sk-"):
            api_key = fallback_key
    if not api_key:
        return []
    try:
        resp = httpx.post(
            "https://api.langsearch.com/v1/web-search",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "query": query,
                "count": max_results,
                "freshness": "noLimit",
                "summary": True,
                "contents": {"text": True, "highlights": True, "maxCharacters": 1600},
            },
            timeout=7.0,
        )
        if resp.status_code != 200:
            logger.debug(f"LangSearch returned HTTP {resp.status_code}")
            return []
        payload = resp.json()
        items = (payload.get("data") or {}).get("webPages", {}).get("value") or []
        out: List[Dict[str, str]] = []
        for item in items:
            url = (item.get("url") or "").strip()
            if not is_safe_public_url(url):
                continue
            highlights = item.get("highlights") or []
            snippet = (
                (item.get("summary") or "").strip()
                or (item.get("snippet") or "").strip()
                or (" ".join(str(h).strip() for h in highlights[:2] if h))
            )
            content = (item.get("text") or snippet).strip()
            out.append({
                "title": (item.get("name") or extract_domain(url) or "Web Source").strip(),
                "url": url,
                "domain": extract_domain(url),
                "snippet": snippet[:420],
                "content": content[:1600],
            })
        return out
    except Exception as exc:
        logger.debug(f"LangSearch skipped/failed: {exc}")
        return []


def _search_tavily(query: str, max_results: int = 4) -> List[Dict[str, str]]:
    """Queries Tavily Search API if TAVILY_API_KEY is configured."""
    api_key = (os.getenv("TAVILY_API_KEY") or "").strip()
    if not api_key:
        return []
    try:
        resp = httpx.post(
            "https://api.tavily.com/search",
            json={
                "api_key": api_key,
                "query": query,
                "max_results": max_results,
                "search_depth": "basic",
                "include_raw_content": False,
            },
            timeout=6.0,
        )
        if resp.status_code != 200:
            return []
        data = resp.json()
        out: List[Dict[str, str]] = []
        for item in data.get("results", []):
            url = (item.get("url") or "").strip()
            if not is_safe_public_url(url):
                continue
            out.append({
                "title": (item.get("title") or extract_domain(url) or "Web Source").strip(),
                "url": url,
                "domain": extract_domain(url),
                "snippet": (item.get("content") or "").strip(),
            })
        return out
    except Exception as exc:
        logger.debug(f"Tavily search skipped/failed: {exc}")
        return []


def _search_serper(query: str, max_results: int = 4) -> List[Dict[str, str]]:
    """Queries Serper Google Search API if SERPER_API_KEY / WEB_SEARCH_API_KEY is configured."""
    api_key = (os.getenv("SERPER_API_KEY") or os.getenv("WEB_SEARCH_API_KEY") or "").strip()
    if not api_key:
        return []
    try:
        resp = httpx.post(
            "https://google.serper.dev/search",
            headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
            json={"q": query, "num": max_results},
            timeout=6.0,
        )
        if resp.status_code != 200:
            return []
        data = resp.json()
        out: List[Dict[str, str]] = []
        for item in data.get("organic", []):
            url = (item.get("link") or "").strip()
            if not is_safe_public_url(url):
                continue
            out.append({
                "title": (item.get("title") or extract_domain(url) or "Web Source").strip(),
                "url": url,
                "domain": extract_domain(url),
                "snippet": (item.get("snippet") or "").strip(),
            })
        return out
    except Exception as exc:
        logger.debug(f"Serper search skipped/failed: {exc}")
        return []


def _search_hn_algolia(query: str, max_results: int = 5) -> List[Dict[str, str]]:
    """Queries HN Algolia public index for official release announcements, docs, and tech articles."""
    keywords = _extract_keywords(query, max_terms=4)
    kw_query = " ".join(keywords) if keywords else query
    try:
        resp = httpx.get(
            "https://hn.algolia.com/api/v1/search",
            params={"query": kw_query, "tags": "story", "hitsPerPage": max_results + 2},
            headers=_API_HEADERS,
            timeout=5.5,
        )
        if resp.status_code != 200:
            return []
        out: List[Dict[str, str]] = []
        for hit in resp.json().get("hits", []):
            url = (hit.get("url") or "").strip()
            if not is_safe_public_url(url):
                continue
            title = (hit.get("title") or extract_domain(url)).strip()
            points = hit.get("points") or 0
            story_text = _clean_html_to_text(hit.get("story_text") or "", max_chars=350)
            snippet = story_text or f"Community-referenced article ({points} pts) on {extract_domain(url)}."
            out.append({
                "title": title,
                "url": url,
                "domain": extract_domain(url),
                "snippet": snippet,
            })
            if len(out) >= max_results:
                break
        return out
    except Exception as exc:
        logger.debug(f"HN Algolia search skipped/failed: {exc}")
        return []


def _search_bing_rss(query: str, max_results: int = 6) -> List[Dict[str, str]]:
    """Retrieves Bing RSS search results and enforces strict keyword relevance to drop spam/ads."""
    keywords = _extract_keywords(query, max_terms=4)
    kw_query = " ".join(keywords) if keywords else query
    try:
        resp = httpx.get(
            "https://www.bing.com/search",
            params={"q": kw_query, "format": "rss"},
            headers=_DEFAULT_HEADERS,
            timeout=5.5,
            follow_redirects=True,
        )
        if resp.status_code != 200 or not resp.text.strip():
            return []
        root = ET.fromstring(resp.text)
        out: List[Dict[str, str]] = []
        for item in root.findall(".//item"):
            raw_link = (item.findtext("link") or "").strip()
            url = _unwrap_redirect_url(raw_link)
            if not is_safe_public_url(url):
                continue
            title = html.unescape((item.findtext("title") or "").strip()) or extract_domain(url)
            desc = _clean_html_to_text(item.findtext("description") or "", max_chars=450)
            cand = {
                "title": title,
                "url": url,
                "domain": extract_domain(url),
                "snippet": desc,
            }
            if _relevance_score(keywords, cand) >= max(1, min(2, len(keywords))):
                out.append(cand)
            if len(out) >= max_results:
                break
        return out
    except Exception as exc:
        logger.debug(f"Bing RSS search skipped/failed: {exc}")
        return []


def _search_wikipedia(query: str, max_results: int = 2) -> List[Dict[str, str]]:
    """Queries English Wikipedia API using distilled topical keywords and fetches intro extracts."""
    keywords = _extract_keywords(query, max_terms=4)
    wiki_q = " ".join(keywords) if keywords else query
    try:
        search_resp = httpx.get(
            "https://en.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "list": "search",
                "srsearch": wiki_q,
                "format": "json",
                "srlimit": max(max_results, 4),
            },
            headers=_API_HEADERS,
            timeout=5.5,
        )
        if search_resp.status_code != 200:
            return []
        hits = search_resp.json().get("query", {}).get("search", [])
        if not hits:
            return []

        titles = [h.get("title", "") for h in hits if h.get("title")]
        if not titles:
            return []

        extract_resp = httpx.get(
            "https://en.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "prop": "extracts",
                "exintro": "1",
                "explaintext": "1",
                "exchars": "1100",
                "titles": "|".join(titles),
                "format": "json",
            },
            headers=_API_HEADERS,
            timeout=5.5,
        )
        extract_by_title: Dict[str, str] = {}
        if extract_resp.status_code == 200:
            pages = extract_resp.json().get("query", {}).get("pages", {})
            for pdata in pages.values():
                t = pdata.get("title", "")
                ex = (pdata.get("extract") or "").strip()
                if t and ex:
                    extract_by_title[t] = ex

        out: List[Dict[str, str]] = []
        for h in hits:
            title = (h.get("title") or "").strip()
            if not title:
                continue
            page_url = f"https://en.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}"
            raw_snippet = _clean_html_to_text(h.get("snippet") or "", max_chars=320)
            extract = extract_by_title.get(title) or raw_snippet
            out.append({
                "title": f"{title} — Wikipedia",
                "url": page_url,
                "domain": "en.wikipedia.org",
                "snippet": raw_snippet or extract[:320],
                "content": extract,
            })
        return out
    except Exception as exc:
        logger.debug(f"Wikipedia search skipped/failed: {exc}")
        return []


def _search_mdn(query: str, max_results: int = 2) -> List[Dict[str, str]]:
    """Queries MDN Web Docs official search API for web/JS/HTTP/browser questions."""
    if not _WEBDEV_QUERY_RE.search(query):
        return []
    keywords = _extract_keywords(query, max_terms=4)
    kw_query = " ".join(keywords) if keywords else query
    try:
        resp = httpx.get(
            "https://developer.mozilla.org/api/v1/search",
            params={"q": kw_query, "size": max_results},
            headers=_API_HEADERS,
            timeout=5.0,
        )
        if resp.status_code != 200:
            return []
        out: List[Dict[str, str]] = []
        for doc in resp.json().get("documents", []):
            mdn_path = (doc.get("mdn_url") or "").strip()
            if not mdn_path:
                continue
            url = f"https://developer.mozilla.org{mdn_path}"
            if not is_safe_public_url(url):
                continue
            out.append({
                "title": f"{(doc.get('title') or 'MDN Doc').strip()} — MDN",
                "url": url,
                "domain": "developer.mozilla.org",
                "snippet": (doc.get("summary") or "").strip(),
            })
        return out
    except Exception as exc:
        logger.debug(f"MDN search skipped/failed: {exc}")
        return []


def _search_stackexchange(query: str, max_results: int = 2) -> List[Dict[str, str]]:
    """Queries StackOverflow via StackExchange API for programming & debugging queries."""
    if not _CODING_QUERY_RE.search(query):
        return []
    keywords = _extract_keywords(query, max_terms=4)
    kw_query = " ".join(keywords) if keywords else query
    try:
        resp = httpx.get(
            "https://api.stackexchange.com/2.3/search/advanced",
            params={
                "order": "desc",
                "sort": "relevance",
                "q": kw_query,
                "site": "stackoverflow",
                "pagesize": max_results,
            },
            headers=_API_HEADERS,
            timeout=5.0,
        )
        if resp.status_code != 200:
            return []
        out: List[Dict[str, str]] = []
        for item in resp.json().get("items", []):
            url = (item.get("link") or "").strip()
            if not is_safe_public_url(url):
                continue
            title = html.unescape((item.get("title") or "Stack Overflow Discussion").strip())
            tags = ", ".join(item.get("tags", [])[:4])
            score = item.get("score", 0)
            ans_count = item.get("answer_count", 0)
            out.append({
                "title": f"{title} (Stack Overflow)",
                "url": url,
                "domain": "stackoverflow.com",
                "snippet": f"Stack Overflow Q&A (score: {score}, answers: {ans_count}, tags: {tags}).",
            })
        return out
    except Exception as exc:
        logger.debug(f"StackExchange search skipped/failed: {exc}")
        return []


def _search_arxiv(query: str, max_results: int = 2) -> List[Dict[str, str]]:
    """Queries arXiv API when research, scientific, or CS-theory keywords are present."""
    if not _RESEARCH_QUERY_RE.search(query):
        return []
    keywords = _extract_keywords(query, max_terms=4)
    kw_query = " ".join(keywords) if keywords else query
    try:
        resp = httpx.get(
            "https://export.arxiv.org/api/query",
            params={"search_query": f"all:{kw_query}", "max_results": max_results},
            headers=_API_HEADERS,
            timeout=5.5,
        )
        if resp.status_code != 200:
            return []
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        root = ET.fromstring(resp.text)
        out: List[Dict[str, str]] = []
        for entry in root.findall("atom:entry", ns):
            title = re.sub(r"\s+", " ", (entry.findtext("atom:title", "", ns) or "").strip())
            summary = re.sub(r"\s+", " ", (entry.findtext("atom:summary", "", ns) or "").strip())
            url = (entry.findtext("atom:id", "", ns) or "").strip()
            if title and is_safe_public_url(url):
                out.append({
                    "title": f"{title} (arXiv)",
                    "url": url,
                    "domain": "arxiv.org",
                    "snippet": summary[:420],
                    "content": summary[:1200],
                })
        return out
    except Exception as exc:
        logger.debug(f"arXiv search skipped/failed: {exc}")
        return []


def _fetch_page_content(url: str, max_chars: int = 1500) -> str:
    """Safely fetches a public webpage and extracts readable body text."""
    if not is_safe_public_url(url):
        return ""
    try:
        with httpx.Client(headers=_DEFAULT_HEADERS, timeout=4.2, follow_redirects=True) as client:
            resp = client.get(url)
        if resp.status_code != 200:
            return ""
        ctype = (resp.headers.get("content-type") or "").lower()
        if "text/html" not in ctype and "text/plain" not in ctype and "xhtml" not in ctype:
            return ""
        raw = resp.text[:250_000]
        if "text/plain" in ctype:
            return raw.strip()[:max_chars]
        return _clean_html_to_text(raw, max_chars=max_chars)
    except Exception:
        return ""


_LOW_QUALITY_DOMAINS = {
    "dictionary.cambridge.org",
    "merriam-webster.com",
    "dictionary.com",
    "collinsdictionary.com",
    "oxfordlearnersdictionaries.com",
    "thesaurus.com",
    "vocabulary.com",
    "urbandictionary.com",
    "wordreference.com",
    "wiktionary.org",
    "en.wiktionary.org",
    "pinterest.com",
    "pathwalla.com",
}
_DICTIONARY_INTENT_RE = re.compile(r"\b(dictionary|synonym|synonyms|antonym|antonyms|pronunciation|etymology|spelling)\b", re.I)


def _is_low_quality_domain(domain: str, query: str) -> bool:
    """Filters dictionary/thesaurus/pinboard noise unless the student explicitly asks for a dictionary lookup."""
    dom = (domain or "").strip().lower()
    if not dom or _DICTIONARY_INTENT_RE.search(query or ""):
        return False
    if dom in _LOW_QUALITY_DOMAINS:
        return True
    if dom.startswith("dictionary.") or dom.endswith(".dictionary.com"):
        return True
    return False


def _select_diverse_sources(
    query: str,
    candidates: List[Dict[str, str]],
    max_sources: int = 4,
) -> List[Dict[str, str]]:
    """Scores relevance, filters low-quality noise domains, deduplicates by URL, and balances across distinct domains."""
    keywords = _extract_keywords(query, max_terms=5)
    seen_urls = set()
    scored: List[tuple[int, Dict[str, str]]] = []
    for c in candidates:
        u = (c.get("url") or "").strip()
        if not u or u in seen_urls or not is_safe_public_url(u):
            continue
        dom = c.get("domain") or extract_domain(u)
        if _is_low_quality_domain(dom, query):
            continue
        seen_urls.add(u)
        rel = _relevance_score(keywords, c)
        if keywords and rel == 0:
            continue
        scored.append((rel, c))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    unique = [pair[1] for pair in scored]

    chosen: List[Dict[str, str]] = []
    seen_domains = set()
    remainder: List[Dict[str, str]] = []

    for c in unique:
        dom = c.get("domain") or extract_domain(c["url"])
        if dom and dom not in seen_domains:
            seen_domains.add(dom)
            chosen.append(c)
            if len(chosen) >= max_sources:
                return chosen
        else:
            remainder.append(c)

    for c in remainder:
        if len(chosen) >= max_sources:
            break
        chosen.append(c)
    return chosen


def perform_live_web_research(
    query: str,
    max_results: int = 4,
    fetch_pages: bool = True,
) -> Dict[str, Any]:
    """Searches multiple web sources in parallel, retrieves webpage excerpts, and builds citations."""
    q = (query or "").strip()
    if not q:
        return {"ok": False, "query": q, "sources": [], "context_block": "", "error": "Query cannot be empty."}

    max_results = max(1, min(8, int(max_results or 4)))
    all_candidates: List[Dict[str, str]] = []

    with ThreadPoolExecutor(max_workers=7) as pool:
        futures = [
            pool.submit(_search_langsearch, q, max_results),
            pool.submit(_search_tavily, q, max_results),
            pool.submit(_search_serper, q, max_results),
            pool.submit(_search_hn_algolia, q, max_results),
            pool.submit(_search_wikipedia, q, 2),
            pool.submit(_search_mdn, q, 2),
            pool.submit(_search_stackexchange, q, 2),
            pool.submit(_search_arxiv, q, 2),
            pool.submit(_search_bing_rss, q, max_results),
        ]
        for fut in as_completed(futures):
            try:
                res = fut.result()
                if res:
                    all_candidates.extend(res)
            except Exception:
                pass

    selected = _select_diverse_sources(q, all_candidates, max_sources=max_results)

    if fetch_pages and selected:
        to_fetch = [item for item in selected if not (item.get("content") or "").strip()]
        if to_fetch:
            with ThreadPoolExecutor(max_workers=min(4, len(to_fetch))) as pool:
                fut_map = {pool.submit(_fetch_page_content, item["url"], 1500): item for item in to_fetch}
                for fut, item in fut_map.items():
                    try:
                        extracted = fut.result()
                        if extracted and len(extracted) > len(item.get("snippet") or ""):
                            item["content"] = extracted
                    except Exception:
                        pass

    sources: List[Dict[str, Any]] = []
    context_lines: List[str] = []
    for idx, item in enumerate(selected, start=1):
        title = item.get("title") or item.get("domain") or f"Web Source {idx}"
        url = item["url"]
        domain = item.get("domain") or extract_domain(url)
        excerpt = (item.get("snippet") or item.get("content") or "").strip()
        full_body = (item.get("content") or excerpt).strip()
        if not excerpt:
            excerpt = f"Web resource from {domain}."

        sources.append({
            "source_type": "web",
            "title": title,
            "document_name": title,
            "filename": domain or title,
            "url": url,
            "domain": domain,
            "page_number": 1,
            "excerpt": excerpt[:420],
            "content": full_body[:1600],
            "chunk_index": idx - 1,
        })

        context_lines.append(
            f"[Web Result {idx}] {title}\n"
            f"URL: {url}\n"
            f"Domain: {domain}\n"
            f"Retrieved Content:\n{full_body[:1200]}"
        )

    return {
        "ok": True,
        "query": q,
        "sources": sources,
        "context_block": "\n\n---\n\n".join(context_lines),
        "facts_count": len(sources),
        "grounded": len(sources) > 0,
    }


class WebResearchTool(BaseTool):
    name = "web_research"
    description = (
        "Searches multiple live websites and public documentation/knowledge APIs, "
        "retrieving verified content with clickable URL citations."
    )
    args_model = WebResearchInput
    parameters_schema = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": (
                    "Topic or question to research online, e.g. 'latest Python stable features' "
                    "or 'compare React 19 vs React 18'."
                ),
            },
            "max_results": {
                "type": "integer",
                "description": "Maximum number of diverse website sources to retrieve (1-10).",
            },
        },
        "required": ["query"],
    }

    def execute(self, query: str, max_results: int = 4, **kwargs) -> Dict[str, Any]:
        q = (query or "").strip()
        if not q:
            return {"ok": False, "error": "Query cannot be empty."}

        res = perform_live_web_research(q, max_results=max_results, fetch_pages=True)
        facts: List[Dict[str, str]] = [
            {
                "title": s["title"],
                "source": s["url"],
                "domain": s["domain"],
                "fact": s.get("content") or s.get("excerpt") or "",
            }
            for s in res.get("sources", [])
        ]

        return {
            "ok": True,
            "query": q,
            "facts_count": len(facts),
            "retrieved_facts": facts,
            "sources": res.get("sources", []),
            "grounded": bool(facts),
            "distinction_notice": (
                "Retrieved facts above come directly from live external web sources; "
                "subsequent explanations synthesize and cite those URLs."
            ),
        }
