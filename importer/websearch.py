"""Web search (DuckDuckGo's plain-HTML page), no account or key needed.

Used to find chord pages on any site (importer/search.py) and a song's
Spotify track or YouTube video (importer/spotify.py, importer/youtube.py).
"""

import html
import re
import urllib.parse
from dataclasses import dataclass

from .fetch import FetchError, browser_download, download


class SearchBusy(FetchError):
    """After many searches in a short time DuckDuckGo asks to prove we're human."""


@dataclass
class Hit:
    url: str
    label: str  # the result's title


def duckduckgo(query):
    url = "https://html.duckduckgo.com/html/?q=" + urllib.parse.quote(query)
    page = download(url)
    hits = parse_hits(page)
    if not hits and "anomaly" in page.lower():
        # plain downloads get a "are you human" page where the browser engine often doesn't
        try:
            page = browser_download(url)
        except Exception as e:  # not installed, or Playwright's own errors
            raise SearchBusy(f"the web search is busy, and the browser engine failed ({e})") from e
        hits = parse_hits(page)
        if not hits and "anomaly" in page.lower():
            raise SearchBusy("the web search is busy (too many searches); try again in a few minutes")
    return hits


def parse_hits(page):
    hits = []
    for href, label in re.findall(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', page, re.S):
        href = html.unescape(href)
        target = urllib.parse.parse_qs(urllib.parse.urlparse(href).query).get("uddg")
        url = target[0] if target else href
        if url.startswith("//"):
            url = "https:" + url
        if url.startswith("http") and "duckduckgo.com" not in url:
            hits.append(Hit(url, html.unescape(re.sub(r"<[^>]+>", "", label)).strip()))
    return hits
