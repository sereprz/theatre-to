"""Plain HTTP GETs for scrapers."""

import json
import urllib.request

USER_AGENT = "Mozilla/5.0 (theatre-listings)"


def get_text(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode(resp.headers.get_content_charset() or "utf-8")


def get_json(url: str):
    return json.loads(get_text(url))
