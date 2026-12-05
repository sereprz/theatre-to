"""Red61 box offices (a WordPress-based ticketing platform; "Powered by red61" in the footer).

The events listing links each production's page (/event/<id>). Each page carries every bookable
performance as JSON in a `data-performances` attribute: exact local date and time, already limited
to upcoming performances. Sold-out performances are still listed.

Params:
  events_url     the box office's events listing, e.g. https://tickets.coalminetheatre.com/events/
  default_venue  {name, address}; Red61 pages name the venue but often leave the address blank
"""

import html
import json
import re
from datetime import datetime
from urllib.parse import urljoin

from ..config import Source
from ..http import get_text
from ..schema import Show, Venue
from . import Context


def event_links(listing: str, base: str) -> list[str]:
    seen = dict.fromkeys(re.findall(r'href="([^"]*/event/[0-9:]+)/?"', listing))
    return [urljoin(base, link) for link in seen]


def _text(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def parse_event_page(page: str) -> dict:
    """{'title', 'venue', 'address', 'image', 'performances': [datetime, ...]}. Raises ValueError."""
    title = re.search(r'<meta property="og:title" content="([^"]*)"', page)
    data = re.search(r"data-performances='([^']*)'", page)
    if not title or not data:
        raise ValueError("no og:title or data-performances on event page")
    performances = json.loads(html.unescape(data[1]))
    starts = sorted(
        datetime.strptime(p["performanceRealTime"], "%Y-%m-%d %H:%M:%S")
        for slots in (performances.get("times") or {}).values()
        for p in slots
    )
    venue = address = None
    if section := re.search(r'class="venu-main".*?<h3>(.*?)</h3>\s*<div class="addres-pin">(.*?)</div>', page, re.S):
        venue = _text(section[1]) or None
        address = ", ".join(t for t in (_text(p) for p in re.findall(r"<p>(.*?)</p>", section[2], re.S)) if t) or None
    image = re.search(r'<meta property="og:image" content="([^"]+)"', page)
    return {"title": _text(title[1]), "venue": venue, "address": address,
            "image": html.unescape(image[1]) if image else None, "performances": starts}


def fetch(source: Source, ctx: Context) -> tuple[list[Show], dict]:
    p = source.params
    default = p["default_venue"]
    links = event_links(get_text(p["events_url"]), p["events_url"])
    shows, warnings = [], []
    for link in links:
        try:
            event = parse_event_page(get_text(link))
        except ValueError as e:
            warnings.append(f"{link}: {e}")
            continue
        if not event["performances"]:
            warnings.append(f"{event['title']}: no bookable performances listed")
        venue = Venue(
            name=event["venue"] or default["name"],
            address=event["address"] or (default.get("address") if event["venue"] in (None, default["name"]) else None),
        )
        for start in event["performances"]:
            shows.append(Show(
                source_id=source.id, title=event["title"], date=start.date(), start_time=start.strftime("%H:%M"),
                venue=venue, url=link, ticket_url=link, image_url=event["image"],
            ))
    return shows, {"events_checked": len(links), "warnings": warnings}
