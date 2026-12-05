from datetime import date

from listings.pipeline import prune_snapshots


def make(root, day, source):
    path = root / day / f"{source}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{}")
    return path


def test_prunes_old_snapshots_but_keeps_each_sources_latest(tmp_path):
    old_a = make(tmp_path, "2026-09-01", "a")
    old_b = make(tmp_path, "2026-09-01", "b")      # b's only snapshot: kept although it is old
    recent_a = make(tmp_path, "2026-11-20", "a")
    deleted = prune_snapshots(date(2026, 11, 26), keep_days=10, root=tmp_path)
    assert deleted == [old_a]
    assert not old_a.exists() and old_b.exists() and recent_a.exists()


def test_removes_emptied_date_folders(tmp_path):
    make(tmp_path, "2026-09-01", "a")
    make(tmp_path, "2026-11-20", "a")
    prune_snapshots(date(2026, 11, 26), keep_days=10, root=tmp_path)
    assert not (tmp_path / "2026-09-01").exists()


def test_keeps_everything_inside_the_window(tmp_path):
    make(tmp_path, "2026-11-16", "a")
    make(tmp_path, "2026-11-26", "a")
    assert prune_snapshots(date(2026, 11, 26), keep_days=10, root=tmp_path) == []


def test_title_punctuation_changes_are_not_reported_as_gone(tmp_path, monkeypatch):
    from listings import pipeline
    from listings.config import Source
    from listings.schema import Show, Venue

    def row(title, day):
        return Show(source_id="a", title=title, date=day, venue=Venue(name="Hall"))

    prev = {"run_date": "2026-11-19", "shows": [row("Sex Dalmatian's Show", date(2026, 12, 16)).model_dump(mode="json"),
                                                row("Dropped", date(2026, 12, 17)).model_dump(mode="json")]}
    monkeypatch.setattr(pipeline, "_previous_snapshot", lambda source_id, before: prev)
    source = Source(id="a", type="venue", adapter="squarespace", params={})
    warnings = pipeline._check(source, [row("Sex Dalmatian’s Show", date(2026, 12, 16))], date(2026, 12, 5))
    assert warnings == ["no longer listed: Dropped 2026-12-17"]
