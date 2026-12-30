"""Plain HTTP GETs for scrapers."""

import json
import re
import urllib.error
import urllib.request

USER_AGENT = "Mozilla/5.0 (theatre-listings)"

# Headers that show who answered: the site itself, or a firewall or CDN in front of it.
# AWS WAF answers 405 with "x-amzn-waf-action: captcha" when it wants a CAPTCHA solved.
DIAGNOSTIC_HEADERS = ("x-amzn-waf-action", "server", "via", "x-cache", "cf-mitigated", "sg-captcha", "allow",
                      "retry-after", "content-type")


def _describe(url: str, headers, body: str) -> str:
    """One line on an unusable response: the URL, telling headers and the start of the body."""
    parts = [url] + [f"{h}: {headers[h]}" for h in DIAGNOSTIC_HEADERS if headers.get(h)]
    parts.append(f"body: {body[:300]!r}" if body.strip() else "body: empty")
    return re.sub(r"\s+", " ", "; ".join(parts))


def _get(url: str):
    """(status, headers, text)"""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.headers, resp.read().decode(resp.headers.get_content_charset() or "utf-8")
    except urllib.error.HTTPError as e:
        try:
            body = e.read(2000).decode("utf-8", "replace")
        except Exception as read_error:  # never let the diagnostics hide the original error
            body = f"(unreadable: {type(read_error).__name__})"
        e.msg = f"{e.msg} [{_describe(e.url or url, e.headers, body)}]"  # shows up in str(e), and so in the run's log
        raise


def get_text(url: str) -> str:
    return _get(url)[2]


def get_json(url: str):
    status, headers, text = _get(url)
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        # A bot check can answer 200 or 202 with an HTML page where JSON was expected.
        raise json.JSONDecodeError(f"{e.msg} [HTTP {status}; {_describe(url, headers, text)}]", e.doc, e.pos) from None
