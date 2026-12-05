from datetime import date

import pytest

from listings.adapters.theatrecentre import parse_cards, parse_performance, performance_lines
from listings.dates import Unparsed

RUN = (date(2026, 11, 11), date(2026, 11, 28))


@pytest.mark.parametrize("line, expected", [
    ("Thursday, November 12 – 7:00PM (PREVIEW)", [(date(2026, 11, 12), "19:00")]),
    ("Wednesday, Nov 11 – 8pm (Preview)", [(date(2026, 11, 11), "20:00")]),
    ("Tuesday November 17 – 7:00PM", [(date(2026, 11, 17), "19:00")]),
    ("Saturday, Nov 21 – 2pm & 8pm", [(date(2026, 11, 21), "14:00"), (date(2026, 11, 21), "20:00")]),
    ("Saturday, November 14 – 7:00PM (OPENING )", [(date(2026, 11, 14), "19:00")]),
])
def test_parse_performance(line, expected):
    assert parse_performance(line, *RUN) == expected


def test_year_comes_from_the_run_across_new_year():
    assert parse_performance("Saturday, January 2 – 2pm", date(2026, 12, 28), date(2027, 1, 3)) == [(date(2027, 1, 2), "14:00")]


@pytest.mark.parametrize("line", ["Friday, December 4 – 7pm", "Sometime soon"])
def test_lines_outside_the_run_or_unparseable_raise(line):
    with pytest.raises(Unparsed):
        parse_performance(line, *RUN)


EVENT = """<body><h3><span class="raven-heading-title ">Performance Dates</span></h3>
<p><span>Thursday, February 4 &#8211; 7pm<br />
Sunday, February 7 &#8211; 1pm</span></p>
<p class="jet-listing-dynamic-field__content">This performance is 3 hours + Intermission </p></body>"""


def test_performance_lines_stop_at_the_next_block():
    assert performance_lines(EVENT) == ["Thursday, February 4 – 7pm", "Sunday, February 7 – 1pm"]


def test_page_without_performance_dates_is_not_a_performance():
    assert performance_lines("<body><h3>Venue</h3><p>Café/Bar</p></body>") is None


CARD = """<div class="jet-listing-grid__item jet-listing-dynamic-post-1" data-post-id="1">
<div class="jet-engine-listing-overlay-wrap" data-url="https://tc.example/event/henry/">
<img src="https://tc.example/wordpress/wp-content/uploads/2026/11/Henry-IV.png" alt="">
<div>Feb 4, 2027 -</div><div>Feb 14, 2027</div><h2>Henry IV</h2>
<div>A World Premiere | Presented by Shakespeare BASH&#8217;d</div><div>BMO Incubator</div>
<a href="http://tc.vbotickets.com/event/henry_iv/215414"><span>Get Tickets</span></a></div></div>"""


def test_parse_cards():
    [card] = parse_cards(CARD)
    assert (card["title"], card["start"], card["end"]) == ("Henry IV", date(2027, 2, 4), date(2027, 2, 14))
    assert card["presenter"] == "Shakespeare BASH’d" and card["producer"] is None
    assert card["room"] == "BMO Incubator"
    assert card["ticket_url"] == "https://tc.vbotickets.com/event/henry_iv/215414"
    assert card["image"] == "https://tc.example/wordpress/wp-content/uploads/2026/11/Henry-IV.png"
