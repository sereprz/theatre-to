"""WordPress sites running The Events Calendar plugin (URLs like /events/list/, /event/<slug>/).

Reads the plugin's REST API, /wp-json/tribe/events/v1/events, which lists one entry per performance
with its local start and end time.

Params:
  url            site root, e.g. https://www.factorytheatre.ca
  default_venue  {name, address}, used when an event has no venue attached
  categories     optional list of category slugs to keep (default: all)
  crawl_delay    seconds between requests, from the site's robots.txt (default 0)
"""

import re
import time
from datetime import datetime
from html import unescape
from urllib.parse import urlencode

from ..config import Source
from ..http import get_json
from ..schema import Show, Venue
from . import Context

MAX_PAGES = 20


def _venue(event: dict, default: dict) -> Venue:
    v = event.get("venue")
    if not isinstance(v, dict) or not v.get("venue"):
        return Venue(**default)
    address = ", ".join(x for x in (v.get("address"), v.get("city"), v.get("province") or v.get("state")) if x)
    return Venue(name=v["venue"], address=address or None)


def _image(event: dict) -> str | None:
    """The featured image, else the first image in the description (Factory puts its banner there)."""
    if isinstance(event.get("image"), dict) and event["image"].get("url"):
        return event["image"]["url"]
    m = re.search(r'<img\b[^>]*\bsrc="([^"]+)"', event.get("description") or "")
    return unescape(m[1]) if m else None


def to_shows(events: list[dict], source: Source) -> list[Show]:
    p = source.params
    keep = set(p.get("categories") or [])
    shows = []
    for e in events:
        if e.get("status") != "publish" or e.get("hide_from_listings") or e.get("all_day"):
            continue
        if keep and not keep & {c["slug"] for c in e.get("categories") or []}:
            continue
        start = datetime.strptime(e["start_date"], "%Y-%m-%d %H:%M:%S")
        end = datetime.strptime(e["end_date"], "%Y-%m-%d %H:%M:%S") if e.get("end_date") else None
        shows.append(Show(
            source_id=source.id,
            title=unescape(e["title"]).strip(),
            date=start.date(),
            start_time=start.strftime("%H:%M"),
            end_time=end.strftime("%H:%M") if end and end.date() == start.date() and end > start else None,
            venue=_venue(e, p["default_venue"]),
            featured=bool(e.get("featured")),
            url=e.get("website") or e["url"],
            image_url=_image(e),
        ))
    return shows


def fetch_events(root: str, today, crawl_delay: float = 0, get_json=get_json, sleep=time.sleep) -> list[dict]:
    url = f"{root.rstrip('/')}/wp-json/tribe/events/v1/events?" + urlencode({"start_date": today.isoformat(), "per_page": 50})
    events = []
    for _ in range(MAX_PAGES):
        data = get_json(url)
        events += data.get("events") or []
        url = data.get("next_rest_url")
        if not url:
            break
        sleep(crawl_delay)
    return events


def fetch(source: Source, ctx: Context) -> tuple[list[Show], dict]:
    events = fetch_events(source.params["url"], ctx.today, source.params.get("crawl_delay", 0))
    return to_shows(events, source), {"events_in_feed": len(events)}
