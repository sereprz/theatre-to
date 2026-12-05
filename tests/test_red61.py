import json
from datetime import datetime
from html import escape

import pytest

from listings.adapters.red61 import event_links, parse_event_page


def page(times, venue="The Coal Mine Theatre", address_lines=("", ""), image="https://tix.example/ab.jpg"):
    perfs = {"dates": [], "times": {
        d: [{"id": f"x:{i}", "performanceRealTime": t} for i, t in enumerate(ts)] for d, ts in times.items()
    }}
    paras = "".join(f"<p>{a}</p>" for a in address_lines)
    return f"""<meta property="og:title" content="American Buffalo" />
<meta property="og:image" content="{image}" />
<div id="event-data" data-performances='{escape(json.dumps(perfs), quote=True)}'></div>
<section class="venu-main"><h2 class="heading2">Venue</h2><div class="row"><div class="col-lg-3">
<h3>{venue}</h3>
<div class="addres-pin">{paras}</div></div></div></section>"""


def test_parses_performances_sorted():
    info = parse_event_page(page({
        "28/11/2026": ["2026-11-28 19:30:00", "2026-11-28 14:00:00"],
        "26/11/2026": ["2026-11-26 19:30:00"],
    }))
    assert info["title"] == "American Buffalo"
    assert info["performances"] == [
        datetime(2026, 11, 26, 19, 30), datetime(2026, 11, 28, 14, 0), datetime(2026, 11, 28, 19, 30),
    ]
    assert (info["venue"], info["address"]) == ("The Coal Mine Theatre", None)
    assert info["image"] == "https://tix.example/ab.jpg"


def test_reads_address_when_present():
    info = parse_event_page(page({}, venue="Hall", address_lines=("1 Main St", "Toronto")))
    assert (info["venue"], info["address"]) == ("Hall", "1 Main St, Toronto")


def test_page_without_performance_data_raises():
    with pytest.raises(ValueError):
        parse_event_page('<meta property="og:title" content="X" />')


def test_event_links_are_deduped_and_absolute():
    listing = '<a href="/event/330:23">Book Now</a><a href="/event/330:23">x</a><a href="/event/330:24/">y</a>'
    assert event_links(listing, "https://tix.example/events/") == [
        "https://tix.example/event/330:23", "https://tix.example/event/330:24",
    ]
