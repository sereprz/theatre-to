"""Citadel + Compagnie (citadelcie.com): WordPress with a custom theme.

The WP REST API lists events and their seasons but not their dates, so this reads each current
season's event pages. Two layouts exist:
  - standard: an `event-single__dates` block ("Dec 16-19, 2026 @ 8PM<br>Dec 20, 2026 @ 3PM") and an
    `event-single__livestream-info` block (venue, address, then credit lines)
  - festival (Night Shift, Citadel Dance Exchange): the dates are the first matching <h3> in the
    body, followed by a <p> with venue and address

A date range with a time ("Dec 16-19 @ 8PM") is read as one performance per day. A range with no
time (a festival whose programme isn't out yet) yields no rows and a warning instead.

Params:
  url  site root, e.g. https://www.citadelcie.com
"""

import html
import re
from datetime import date, timedelta

from ..config import Source
from ..http import get_json, get_text
from ..schema import Show, Venue
from . import Context

PRESENTER = "Citadel + Compagnie"
MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
TIME = r"\d{1,2}(?::\d{2})?\s*[ap]\.?m\.?"
DATE_LINE = re.compile(
    rf"^(?P<m1>[a-z]{{3,9}})\.? (?P<d1>\d{{1,2}})"
    rf"(?:\s*[-–]\s*(?:(?P<m2>[a-z]{{3,9}})\.? )?(?P<d2>\d{{1,2}}))?"
    rf",? (?P<y>\d{{4}})"
    rf"(?:\s*@\s*(?P<times>{TIME}(?:\s*(?:&|,|and)\s*{TIME})*))?$",
    re.I,
)


class Unparsed(ValueError):
    pass


def _text(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", fragment))).strip()


def _lines(fragment: str) -> list[str]:
    parts = re.split(r"<br\s*/?>|</?p\b[^>]*>", fragment)
    return [t for t in (_text(p) for p in parts) if t]


def _month(name: str) -> int:
    try:
        return MONTHS[name[:3].lower()]
    except KeyError:
        raise Unparsed(f"unknown month {name!r}") from None


def _time(text: str) -> str:
    m = re.match(r"(\d{1,2})(?::(\d{2}))?\s*([ap])", text, re.I)
    hour, minute, half = int(m.group(1)), int(m.group(2) or 0), m.group(3).lower()
    if not 1 <= hour <= 12:
        raise Unparsed(f"bad time {text!r}")
    return f"{hour % 12 + (12 if half == 'p' else 0):02d}:{minute:02d}"


def parse_date_line(line: str) -> tuple[list[date], list[str]]:
    """'Dec 16-19, 2026 @ 8PM' -> ([Dec 16 .. Dec 19], ['20:00']). Raises Unparsed."""
    m = DATE_LINE.match(line.strip())
    if not m:
        raise Unparsed(f"unrecognized date line {line!r}")
    m1 = _month(m["m1"])
    m2 = _month(m["m2"]) if m["m2"] else m1
    end_year = int(m["y"])
    start = date(end_year - (1 if m2 < m1 else 0), m1, int(m["d1"]))
    end = date(end_year, m2, int(m["d2"])) if m["d2"] else start
    if end < start or (end - start).days > 60:
        raise Unparsed(f"implausible range {line!r}")
    days = [start + timedelta(n) for n in range((end - start).days + 1)]
    times = [_time(t) for t in re.findall(TIME, m["times"], re.I)] if m["times"] else []
    return days, times


def _credit(lines: list[str]) -> str:
    """Presenter from the credit lines under the address."""
    for i, line in enumerate(lines):
        if m := re.match(r"presented by (.+)", line, re.I):
            return m[1]
        if m := re.match(r"co-presented with (.+)", line, re.I):
            return f"{PRESENTER}, co-presented with {m[1]}"
        if line.lower() == "co-presented with" and i + 1 < len(lines):
            return f"{PRESENTER}, co-presented with {lines[i + 1]}"
        if line.lower() == "presenter-in-residence" and i + 1 < len(lines):
            return f"{lines[i + 1]} (Presenter-in-Residence at {PRESENTER})"
    return PRESENTER


def parse_event_page(page: str) -> dict:
    """{'date_lines', 'venue', 'address', 'presenter', 'ticket_url'} from an event page."""
    if m := re.search(r'class="[^"]*event-single__dates[^"]*">(.*?)</span>', page, re.S):
        date_lines = _lines(m[1])
        info = re.search(r'class="[^"]*event-single__livestream-info[^"]*">(.*?)</div>', page, re.S)
        info_lines = _lines(info[1]) if info else []
    else:
        body = page[page.find("</header>", page.find("<body")):]
        heading = next(
            (h for h in re.finditer(r"<h3\b[^>]*>(.*?)</h3>", body, re.S) if DATE_LINE.match(_text(h[1]))),
            None,
        )
        if not heading:
            return {"date_lines": [], "venue": None, "address": None, "presenter": PRESENTER, "ticket_url": None}
        date_lines = [_text(heading[1])]
        para = re.search(r"<p\b[^>]*>(.*?)</p>", body[heading.end():], re.S)
        info_lines = _lines(para[1]) if para else []
        tail = body[heading.end():][:3000]
        info_lines += _lines(tail[para.end():]) if para else []
    ticket = re.search(r'<a\s[^>]*?href="([^"]+)"[^>]*>\s*Get Tickets\s*</a>', page, re.S | re.I)
    return {
        "date_lines": date_lines,
        "venue": info_lines[0] if info_lines else None,
        "address": info_lines[1] if len(info_lines) > 1 else None,
        "presenter": _credit(info_lines[2:]),
        "ticket_url": ticket[1] if ticket else None,
    }


def current_seasons(seasons: list[dict], today: date) -> list[dict]:
    """Seasons ('2026-2027', '2026-27-partner-events') that haven't ended. Seasons run Sep–Aug."""
    current = []
    for s in seasons:
        m = re.match(r"(\d{4})-(\d{2,4})\b", s["slug"])
        if not m:
            continue  # 'repertoire', 'workshops'
        end_year = int(m[2]) if len(m[2]) == 4 else int(m[1][:2] + m[2])
        if end_year > today.year or (end_year == today.year and today.month <= 8):
            current.append(s)
    return current


def fetch(source: Source, ctx: Context) -> tuple[list[Show], dict]:
    root = source.params["url"].rstrip("/")
    seasons = current_seasons(get_json(f"{root}/wp-json/wp/v2/season?per_page=100"), ctx.today)
    ids = ",".join(str(s["id"]) for s in seasons)
    events, page = [], 1
    while True:
        batch = get_json(f"{root}/wp-json/wp/v2/event?season={ids}&per_page=100&page={page}"
                         "&_fields=id,slug,link,lang,title")
        events += [e for e in batch if e.get("lang", "en") == "en"]
        if len(batch) < 100:
            break
        page += 1

    shows, warnings = [], []
    for event in events:
        title = _text(event["title"]["rendered"])
        page = get_text(event["link"])
        if "single-event-archived.twig" in page:
            continue  # the theme's template for past events
        info = parse_event_page(page)
        for line in info["date_lines"]:
            try:
                days, times = parse_date_line(line)
            except Unparsed as e:
                warnings.append(f"{title}: {e}")
                continue
            if days[-1] < ctx.today:
                continue
            if not times and len(days) > 1:
                warnings.append(f"{title}: {line!r} has no performance times yet; not listed")
                continue
            for day in days:
                for start in times or [None]:
                    shows.append(Show(
                        source_id=source.id, title=title, date=day, start_time=start,
                        venue=Venue(name=info["venue"] or PRESENTER, address=info["address"]),
                        presenter=info["presenter"], url=event["link"], ticket_url=info["ticket_url"],
                    ))
        if not info["date_lines"]:
            warnings.append(f"{title}: no dates found on {event['link']}")
    return shows, {"seasons": [s["slug"] for s in seasons], "events_checked": len(events), "warnings": warnings}
