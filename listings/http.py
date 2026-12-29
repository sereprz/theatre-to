"""Plain HTTP GETs for scrapers."""

import json
import re
import urllib.error
import urllib.request

USER_AGENT = "Mozilla/5.0 (theatre-listings)"

# Headers that show who refused a request: the site itself, or a firewall or CDN in front of it.
# AWS WAF answers 405 with "x-amzn-waf-action: captcha" when it wants a CAPTCHA solved.
DIAGNOSTIC_HEADERS = ("x-amzn-waf-action", "server", "via", "x-cache", "cf-mitigated", "allow", "retry-after", "content-type")


def describe_error(e: urllib.error.HTTPError) -> str:
    """One line on a refused request: the URL, telling headers and the start of the body."""
    parts = [e.url or ""] + [f"{h}: {e.headers[h]}" for h in DIAGNOSTIC_HEADERS if e.headers.get(h)]
    try:
        body = e.read(2000).decode("utf-8", "replace")
    except Exception as read_error:  # never let the diagnostics hide the original error
        body = f"(unreadable: {type(read_error).__name__})"
    parts.append(f"body: {body[:300]!r}" if body.strip() else "body: empty")
    return re.sub(r"\s+", " ", "; ".join(parts))


def get_text(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.read().decode(resp.headers.get_content_charset() or "utf-8")
    except urllib.error.HTTPError as e:
        e.msg = f"{e.msg} [{describe_error(e)}]"  # shows up in str(e), and so in the run's log
        raise


def get_json(url: str):
    return json.loads(get_text(url))
