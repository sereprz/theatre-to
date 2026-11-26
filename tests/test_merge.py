from datetime import date

from listings.merge import merge
from listings.schema import Show, Venue


def show(source_id, title, venue="Winchester Street Theatre", **kw):
    return Show(source_id=source_id, title=title, date=date(2026, 12, 16), start_time="20:00",
                venue=Venue(name=venue), **kw)


def test_same_performance_from_two_sources_collapses_and_venue_wins():
    rows = merge(
        [
            show("company", "The Big Show!", ticket_url="https://tix", producer="Co"),
            show("venue", "Big Show", url="https://venue/big"),
        ],
        {"company": "company", "venue": "venue"},
    )
    [row] = rows
    assert row["title"] == "Big Show"            # venue's row wins
    assert row["ticket_url"] == "https://tix"    # gaps filled from the company
    assert row["sources"] == ["venue", "company"]


def test_different_venues_stay_separate():
    rows = merge([show("a", "Big Show"), show("b", "Big Show", venue="Other Hall")], {"a": "venue", "b": "venue"})
    assert len(rows) == 2


def test_straight_and_curly_apostrophes_match():
    rows = merge([show("a", "Sex Dalmatian’s Hot Holiday"), show("b", "Sex Dalmatian's Hot Holiday")],
                 {"a": "presenter", "b": "company"})
    assert len(rows) == 1
