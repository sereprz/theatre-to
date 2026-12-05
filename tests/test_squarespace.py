from datetime import datetime
from zoneinfo import ZoneInfo

from listings.adapters.squarespace import fetch_upcoming, to_shows
from listings.config import Source

TZ = ZoneInfo("America/Toronto")
SOURCE = Source(
    id="sa", type="venue", adapter="squarespace",
    params={
        "url": "https://example.com/events",
        "default_venue": {"name": "House", "address": "1 Main St"},
        "exclude_tags": ["workshop"],
    },
)


def item(id, title, start_ms, end_ms, **kw):
    return {"id": id, "title": title, "startDate": start_ms, "endDate": end_ms,
            "fullUrl": f"/events/{id}", "location": {}, "tags": [], "starred": False, **kw}


def ms(*args):
    return int(datetime(*args, tzinfo=TZ).timestamp() * 1000)


SAT_1930, SAT_2100 = ms(2026, 11, 21, 19, 30), ms(2026, 11, 21, 21, 0)


def test_converts_times_and_defaults_venue():
    [show] = to_shows([item("a", " Show A ", SAT_1930, SAT_2100, starred=True)], SOURCE, TZ)
    assert (str(show.date), show.start_time, show.end_time) == ("2026-11-21", "19:30", "21:00")
    assert show.title == "Show A" and show.featured
    assert show.venue.name == "House" and show.url == "https://example.com/events/a"


def test_uses_event_location_when_present():
    loc = {"addressTitle": "Elsewhere", "addressLine1": "9 Side St"}
    [show] = to_shows([item("a", "A", SAT_1930, SAT_2100, location=loc)], SOURCE, TZ)
    assert show.venue.name == "Elsewhere" and show.venue.address == "9 Side St"


def test_drops_excluded_tags():
    items = [item("a", "A", SAT_1930, SAT_2100, tags=["workshop"]), item("b", "B", SAT_1930, SAT_2100)]
    assert [s.title for s in to_shows(items, SOURCE, TZ)] == ["B"]


def test_follows_pagination_until_no_upcoming():
    pages = {
        "https://example.com/events?format=json": {
            "upcoming": [item("a", "A", 1, 2)],
            "pagination": {"nextPage": True, "nextPageUrl": "/events?offset=9"},
        },
        "https://example.com/events?offset=9&format=json": {
            "upcoming": [], "pagination": {"nextPage": True, "nextPageUrl": "/events?offset=8"},
        },
    }
    assert [i["id"] for i in fetch_upcoming("https://example.com/events", get_json=pages.__getitem__)] == ["a"]


def test_image_only_when_asset_url_is_a_file():
    items = [item("a", "A", SAT_1930, SAT_2100, assetUrl="https://cdn.example/content/v1/x/poster.jpg"),
             item("b", "B", SAT_1930, SAT_2100, assetUrl="https://static1.example/static/x/y/z/1792349415592/")]
    assert [s.image_url for s in to_shows(items, SOURCE, TZ)] == ["https://cdn.example/content/v1/x/poster.jpg", None]
