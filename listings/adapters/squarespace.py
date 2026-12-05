"""Squarespace events collections, read through the built-in `?format=json` view.

Params:
  url            events collection URL, e.g. https://www.sweetaction.ca/events
  default_venue  {name, address}, used when an event's location is blank
  exclude_tags   drop events carrying any of these Squarespace tags
"""

from datetime import datetime
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from ..config import Source
from ..http import get_json
from ..schema import Show, Venue
from . import Context

MAX_PAGES = 20


def _with_format(url: str) -> str:
    return url + ("&" if "?" in url else "?") + "format=json"


def fetch_upcoming(url: str, get_json=get_json) -> list[dict]:
    """All items in the collection's `upcoming` list, across pages.

    Squarespace returns the whole upcoming set on the first page and pages through past events after
    that, but follow pagination anyway in case a large collection splits upcoming items.
    """
    parts = urlsplit(url)
    base = f"{parts.scheme}://{parts.netloc}"
    items: dict[str, dict] = {}
    page_url = _with_format(url)
    for _ in range(MAX_PAGES):
        data = get_json(page_url)
        upcoming = data.get("upcoming") or []
        for item in upcoming:
            items[item["id"]] = item
        page = data.get("pagination") or {}
        if not upcoming or not page.get("nextPage"):
            break
        page_url = _with_format(base + page["nextPageUrl"])
    return list(items.values())


def _venue(item: dict, default: dict) -> Venue:
    loc = item.get("location") or {}
    name = (loc.get("addressTitle") or "").strip()
    lines = [(loc.get(k) or "").strip() for k in ("addressLine1", "addressLine2", "addressCountry")]
    address = ", ".join(x for x in lines if x)
    if not name and not address:
        return Venue(**default)
    return Venue(name=name or default["name"], address=address or default.get("address"))


def _image(item: dict) -> str | None:
    """assetUrl is a bare folder ending in '/' when the event has no image."""
    url = item.get("assetUrl") or ""
    return url if url and not url.endswith("/") else None


def to_shows(items: list[dict], source: Source, tz: ZoneInfo) -> list[Show]:
    p = source.params
    base = "{0.scheme}://{0.netloc}".format(urlsplit(p["url"]))
    exclude_tags = set(p.get("exclude_tags", []))
    shows = []
    for item in items:
        if exclude_tags & set(item.get("tags") or []):
            continue
        start = datetime.fromtimestamp(item["startDate"] / 1000, tz)
        end = datetime.fromtimestamp(item["endDate"] / 1000, tz) if item.get("endDate") else None
        shows.append(
            Show(
                source_id=source.id,
                title=item["title"].strip(),
                date=start.date(),
                start_time=start.strftime("%H:%M"),
                end_time=end.strftime("%H:%M") if end else None,
                venue=_venue(item, p["default_venue"]),
                featured=bool(item.get("starred")),
                url=base + item["fullUrl"],
                image_url=_image(item),
            )
        )
    return shows


def fetch(source: Source, ctx: Context) -> tuple[list[Show], dict]:
    items = fetch_upcoming(source.params["url"])
    shows = to_shows(items, source, ZoneInfo(ctx.config.timezone))
    return shows, {"items_in_feed": len(items)}
