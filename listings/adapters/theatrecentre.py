"""The Theatre Centre (theatrecentre.org): WordPress + Elementor/JetEngine, tickets on VBO Tickets.

The What's On page has one card per current event: date range with years, title, a credit line
("Presented by ...", "Co-Produced by ..."), the room, and a Get Tickets link. Each event page lists
its performances under a "Performance Dates" heading, one per line, without a year:
  "Thursday, February 4 – 7pm", "Wednesday, Nov 11 – 8pm (Preview)", "Saturday, Nov 21 – 2pm & 8pm"
The year comes from the card's date range. Events whose page has no "Performance Dates" section
(markets, book launches) are not performances and are skipped.

Params:
  url    the What's On page, e.g. https://theatrecentre.org/whats-on/
  venue  {name, address}
"""

import html
import re
from datetime import date

from ..config import Source
from ..dates import TIME, Unparsed, month, parse_times
from ..http import get_text
from ..schema import Show, Venue
from . import Context

CARD_DATE = re.compile(r"^([a-z]{3,9})\.? (\d{1,2}), (\d{4})", re.I)
WEEKDAY = r"(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*\.?,?\s+"
PERF_LINE = re.compile(
    rf"^(?:{WEEKDAY})?(?P<mon>[a-z]{{3,9}})\.? (?P<day>\d{{1,2}})(?:st|nd|rd|th)?"
    rf"\s*(?:[-–—,@]|at)\s*(?P<times>{TIME}(?:\s*(?:&|,|and)\s*{TIME})*)\s*(?:\((?P<note>[^)]*)\))?\s*$",
    re.I,
)
LOOKS_LIKE_DATE = re.compile(rf"^(?:{WEEKDAY}|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? \d)", re.I)


def text_lines(fragment: str) -> list[str]:
    fragment = re.sub(r"(?is)<(script|style|svg|noscript)\b.*?</\1>", "\n", fragment)
    fragment = re.sub(r"(?i)<br\s*/?>|</(p|div|h[1-6]|li)>", "\n", fragment)
    lines = (re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip() for x in fragment.split("\n"))
    return [line for line in lines if line]


def _card_date(text: str) -> date:
    m = CARD_DATE.match(text)
    if not m:
        raise Unparsed(f"unrecognized card date {text!r}")
    return date(int(m[3]), month(m[1]), int(m[2]))


def _credits(line: str) -> tuple[str | None, str | None]:
    """(presenter, producer) from 'A World Premiere | Co-Produced by X' or 'Presented by Y'."""
    presenter = producer = None
    for part in line.split("|"):
        part = re.sub(r"\s+,", ",", part.strip())
        if m := re.match(r"presented by (.+)", part, re.I):
            presenter = m[1]
        elif m := re.match(r"(?:co-)?produced by (.+)", part, re.I):
            producer = m[1]
    return presenter, producer


def parse_cards(page: str) -> list[dict]:
    starts = [m.start() for m in re.finditer(r'<div class="jet-listing-grid__item ', page)]
    cards = []
    for a, b in zip(starts, starts[1:] + [len(page)]):
        chunk = page[a:b]
        url = re.search(r'data-url="([^"]+)"', chunk)
        lines = text_lines(chunk)
        if not url or len(lines) < 5:
            continue
        ticket = re.search(r'<a[^>]+href="([^"]+)"[^>]*>(?:\s*<[^>]+>)*\s*Get Tickets', chunk)
        image = re.search(r'(?:src="|data-src="|url\()[\'"]?([^"\')\s]+/uploads/[^"\')\s]+)', chunk)
        presenter, producer = _credits(lines[3])
        cards.append({
            "url": url[1], "start": _card_date(lines[0]), "end": _card_date(lines[1]), "title": lines[2],
            "presenter": presenter, "producer": producer, "room": lines[4],
            "ticket_url": ticket[1].replace("http://", "https://", 1) if ticket else None,
            "image": html.unescape(image[1]) if image else None,
        })
    return cards


def performance_lines(page: str) -> list[str] | None:
    """Lines under the 'Performance Dates' heading, or None if the page has no such section."""
    lines = text_lines(page[page.find("<body"):])
    if "Performance Dates" not in lines:
        return None
    following = lines[lines.index("Performance Dates") + 1:]
    taken = []
    for line in following:
        if not LOOKS_LIKE_DATE.match(line):
            break
        taken.append(line)
    return taken


def parse_performance(line: str, start: date, end: date) -> list[tuple[date, str]]:
    """'Thursday, February 4 – 7pm' within a run of start..end -> [(2027-02-04, '19:00')]. Raises Unparsed."""
    m = PERF_LINE.match(line)
    if not m:
        raise Unparsed(f"unrecognized performance line {line!r}")
    for year in sorted({start.year, end.year}):
        try:
            day = date(year, month(m["mon"]), int(m["day"]))
        except ValueError:
            continue
        if start <= day <= end:
            return [(day, t) for t in parse_times(m["times"])]
    raise Unparsed(f"{line!r} falls outside the run {start}..{end}")


def fetch(source: Source, ctx: Context) -> tuple[list[Show], dict]:
    venue = Venue(**source.params["venue"])
    cards = parse_cards(get_text(source.params["url"]))
    shows, warnings, skipped = [], [], []
    for card in cards:
        if card["end"] < ctx.today:
            continue
        lines = performance_lines(get_text(card["url"]))
        if lines is None:
            skipped.append(card["title"])
            continue
        if not lines:
            warnings.append(f"{card['title']}: 'Performance Dates' section is empty")
        for line in lines:
            try:
                performances = parse_performance(line, card["start"], card["end"])
            except Unparsed as e:
                warnings.append(f"{card['title']}: {e}")
                continue
            for day, start_time in performances:
                shows.append(Show(
                    source_id=source.id, title=card["title"], date=day, start_time=start_time, venue=venue,
                    presenter=card["presenter"], producer=card["producer"], url=card["url"],
                    ticket_url=card["ticket_url"], image_url=card["image"],
                ))
    return shows, {"cards": len(cards), "not_performances": skipped, "warnings": warnings}
