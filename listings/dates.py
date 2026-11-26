"""Parsing pieces shared by scrapers that read dates and times out of page text."""

import re

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
TIME = r"\d{1,2}(?::\d{2})?\s*[ap]\.?m\.?"


class Unparsed(ValueError):
    pass


def month(name: str) -> int:
    """'Dec', 'December', 'Sept' -> 12, 12, 9."""
    try:
        return MONTHS[name[:3].lower()]
    except KeyError:
        raise Unparsed(f"unknown month {name!r}") from None


def parse_time(text: str) -> str:
    """'8PM', '7:30 pm', '12 a.m.' -> '20:00', '19:30', '00:00'."""
    m = re.match(r"(\d{1,2})(?::(\d{2}))?\s*([ap])", text.strip(), re.I)
    if not m or not 1 <= int(m[1]) <= 12:
        raise Unparsed(f"bad time {text!r}")
    hour, minute, half = int(m[1]), int(m[2] or 0), m[3].lower()
    return f"{hour % 12 + (12 if half == 'p' else 0):02d}:{minute:02d}"


def parse_times(text: str) -> list[str]:
    """'2PM & 8PM' -> ['14:00', '20:00']."""
    return [parse_time(t) for t in re.findall(TIME, text, re.I)]
