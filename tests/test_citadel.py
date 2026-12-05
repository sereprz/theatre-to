from datetime import date, timedelta

import pytest

from listings.adapters.citadel import Unparsed, current_seasons, parse_date_line, parse_event_page


@pytest.mark.parametrize("line, days, times", [
    ("Dec 16-19, 2026 @ 8PM", [date(2026, 12, d) for d in (16, 17, 18, 19)], ["20:00"]),
    ("Dec 20, 2026 @ 3PM", [date(2026, 12, 20)], ["15:00"]),
    ("Jan 30-Feb 1, 2027 @ 7:30PM", [date(2027, 1, 30), date(2027, 1, 31), date(2027, 2, 1)], ["19:30"]),
    ("Dec 31-Jan 1, 2027 @ 10PM", [date(2026, 12, 31), date(2027, 1, 1)], ["22:00"]),
    ("Sept 9, 2026 @ 2PM & 8PM", [date(2026, 9, 9)], ["14:00", "20:00"]),
    ("Apr 6-17, 2027", [date(2027, 4, 6) + timedelta(n) for n in range(12)], []),
    ("Oct 15-17, 2026 @ 12AM", [date(2026, 10, 15), date(2026, 10, 16), date(2026, 10, 17)], ["00:00"]),
])
def test_parse_date_line(line, days, times):
    assert parse_date_line(line) == (days, times)


@pytest.mark.parametrize("line", ["Coming soon", "Smarch 3, 2026 @ 8PM", "Dec 19-16, 2026 @ 8PM"])
def test_unparseable_lines_raise(line):
    with pytest.raises(Unparsed):
        parse_date_line(line)


STANDARD = """<head><meta property="og:image" content="https://cie.example/poster-1024x684.jpg" /></head>
<body><header>nav</header>
<a href="https://tix.example/1" class="button">Get Tickets</a>
<span class="single-post-area__date event-single__dates">
  Dec 16-19, 2026 @ 8PM<br />
Dec 20, 2026 @ 3PM
</span>
<div class="event-single__livestream-info">
  <p>The Citadel: Ross Centre for Dance<br />
304 Parliament Street</p><p>Co-presented with Echo Chamber</p>
</div></body>"""

FESTIVAL = """<body><header>nav</header>
<h3 class="wp-block-heading">Program</h3>
<h3 id="h-apr" class="wp-block-heading">Apr 6-17, 2027</h3>
<h4>Tickets Coming Soon!</h4>
<p class="wp-block-paragraph">The Citadel: Ross Centre for Dance<br>304 Parliament Street</p>
</body>"""


def test_standard_layout():
    info = parse_event_page(STANDARD)
    assert info["date_lines"] == ["Dec 16-19, 2026 @ 8PM", "Dec 20, 2026 @ 3PM"]
    assert (info["venue"], info["address"]) == ("The Citadel: Ross Centre for Dance", "304 Parliament Street")
    assert info["presenter"] == "Citadel + Compagnie, co-presented with Echo Chamber"
    assert info["ticket_url"] == "https://tix.example/1"
    assert info["image"] == "https://cie.example/poster-1024x684.jpg"


def test_festival_layout():
    info = parse_event_page(FESTIVAL)
    assert info["date_lines"] == ["Apr 6-17, 2027"]
    assert info["venue"] == "The Citadel: Ross Centre for Dance"
    assert info["presenter"] == "Citadel + Compagnie"
    assert info["image"] is None


def test_current_seasons():
    seasons = [{"slug": s} for s in ["2025-2026", "2026-2027", "2026-27-partner-events", "repertoire"]]
    assert [s["slug"] for s in current_seasons(seasons, date(2026, 11, 26))] == ["2026-2027", "2026-27-partner-events"]
    assert [s["slug"] for s in current_seasons(seasons, date(2026, 6, 1))][0] == "2025-2026"
