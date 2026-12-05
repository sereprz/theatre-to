from datetime import date

from listings.adapters.events_calendar import fetch_events, to_shows
from listings.config import Source

SOURCE = Source(id="f", type="venue", adapter="events_calendar",
                params={"url": "https://x.example", "default_venue": {"name": "House", "address": "1 Main St"}})


def event(title="Provisions", start="2026-11-26 19:30:00", end="2026-11-26 21:30:00", **kw):
    return {"title": title, "start_date": start, "end_date": end, "status": "publish", "all_day": False,
            "hide_from_listings": False, "venue": [], "categories": [], "url": "https://x.example/event/p/",
            "website": "", **kw}


def test_one_row_per_event_with_default_venue():
    [show] = to_shows([event(title="Holiday: An &#8220;Improvised&#8221; Musical")], SOURCE)
    assert (str(show.date), show.start_time, show.end_time) == ("2026-11-26", "19:30", "21:30")
    assert show.title == "Holiday: An “Improvised” Musical"
    assert show.venue.name == "House" and show.url == "https://x.example/event/p/"


def test_prefers_show_website_and_event_venue():
    venue = {"venue": "Studio", "address": "125 Bathurst St", "city": "Toronto", "province": "ON"}
    [show] = to_shows([event(website="https://x.example/shows/p/", venue=venue)], SOURCE)
    assert show.url == "https://x.example/shows/p/"
    assert (show.venue.name, show.venue.address) == ("Studio", "125 Bathurst St, Toronto, ON")


def test_skips_hidden_drafts_and_all_day_entries_and_filters_categories():
    events = [event(hide_from_listings=True), event(status="draft"), event(all_day=True),
              event(title="Gala", categories=[{"slug": "fundraiser"}]),
              event(title="Kept", categories=[{"slug": "factory-season"}])]
    source = Source(**{**SOURCE.__dict__, "params": {**SOURCE.params, "categories": ["factory-season"]}})
    assert [s.title for s in to_shows(events, source)] == ["Kept"]


def test_end_time_dropped_when_it_runs_past_midnight():
    [show] = to_shows([event(start="2026-12-31 22:00:00", end="2027-01-01 01:00:00")], SOURCE)
    assert show.end_time is None


def test_follows_pagination_with_crawl_delay():
    pages = {
        "https://x.example/wp-json/tribe/events/v1/events?start_date=2026-11-26&per_page=50":
            {"events": [event()], "next_rest_url": "https://x.example/page2"},
        "https://x.example/page2": {"events": [event(title="B")]},
    }
    slept = []
    events = fetch_events("https://x.example/", date(2026, 11, 26), 10, get_json=pages.__getitem__, sleep=slept.append)
    assert [e["title"] for e in events] == ["Provisions", "B"] and slept == [10]


def test_image_from_featured_image_else_description():
    featured = event(image={"url": "https://x.example/feature.jpg"}, description='<img src="https://x.example/d.png">')
    described = event(image=False, description='<p><img class="a" src="https://x.example/banner.png?a=1&amp;b=2"></p>')
    none = event(image=False, description="<p>No pictures</p>")
    assert [s.image_url for s in to_shows([featured, described, none], SOURCE)] == [
        "https://x.example/feature.jpg", "https://x.example/banner.png?a=1&b=2", None,
    ]
