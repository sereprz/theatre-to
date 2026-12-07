import json
from datetime import date

from listings.config import Source
from listings.merge import merge, write_json
from listings.pipeline import check, previous_rows
from listings.schema import Show, Venue

SOURCE = Source(id="a", type="venue", adapter="squarespace", params={})


def row(title, day, source_id="a", **kw):
    return Show(source_id=source_id, title=title, date=day, venue=Venue(name="Hall"), **kw)


def test_previous_rows_splits_merged_performances_back_into_sources(tmp_path):
    path = tmp_path / "shows.json"
    rows = merge([row("Big Show", date(2026, 12, 16), "venue", url="https://v"),
                  row("Big Show", date(2026, 12, 16), "company", producer="Co"),
                  row("Solo", date(2026, 12, 17), "venue")],
                 {"venue": "venue", "company": "company"})
    for r in rows:
        r["image"] = None
    write_json(rows, path, "2026-12-05T13:47:41Z")
    by_source, run_date = previous_rows(path)
    assert run_date == "2026-12-05"
    assert [r.title for r in by_source["venue"]] == ["Big Show", "Solo"]
    [company] = by_source["company"]
    assert company.source_id == "company" and company.producer == "Co" and company.url == "https://v"


def test_previous_rows_without_a_file(tmp_path):
    assert previous_rows(tmp_path / "missing.json") == ({}, None)


def test_title_punctuation_changes_are_not_reported_as_gone():
    prev = [row("Sex Dalmatian's Show", date(2026, 12, 16)), row("Dropped", date(2026, 12, 17))]
    warnings = check(SOURCE, [row("Sex Dalmatian’s Show", date(2026, 12, 16))], prev, "2026-12-05")
    assert warnings == ["no longer listed: Dropped 2026-12-17"]


def test_warns_on_a_sharp_drop_and_on_empty_first_runs():
    prev = [row(f"S{i}", date(2026, 12, 16)) for i in range(4)]
    assert check(SOURCE, prev[:1], prev, "2026-12-05")[0] == "1 upcoming rows, down from 4 still-upcoming on 2026-12-05"
    assert check(SOURCE, [], None, None) == ["returned no upcoming rows"]
