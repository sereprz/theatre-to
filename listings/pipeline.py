"""Run every source, snapshot its rows, check them against the last run, write the JSON output."""

import json
import re
import shutil
import traceback
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from . import adapters, images, merge
from .config import ROOT, Config, Source
from .schema import Show

SNAPSHOTS = ROOT / "snapshots"
OUTPUT = ROOT / "out" / "shows.json"
IMAGES = ROOT / "out" / "images"
SITE_PAGE = ROOT / "index.html"  # copied next to shows.json, so out/ is the whole static site
DROP_WARN_RATIO = 0.5  # warn when a source returns under half of last run's upcoming rows


def _snapshot_path(source_id: str, day: date) -> Path:
    return SNAPSHOTS / day.isoformat() / f"{source_id}.json"


def _previous_snapshot(source_id: str, before: date) -> dict | None:
    days = sorted((p.parent.name for p in SNAPSHOTS.glob(f"*/{source_id}.json")), reverse=True)
    for d in days:
        if d < before.isoformat():
            return json.loads(_snapshot_path(source_id, date.fromisoformat(d)).read_text())
    return None


def prune_snapshots(today: date, keep_days: int, root: Path = SNAPSHOTS) -> list[Path]:
    """Delete snapshots older than keep_days, except each source's latest one, so a source that has
    been failing for a long time still has rows to fall back on. Returns the deleted files."""
    files = sorted(root.glob("*/*.json"))
    latest = {}
    for f in files:  # sorted by date folder, so the last one seen per source is its latest
        latest[f.stem] = f
    cutoff = (today - timedelta(days=keep_days)).isoformat()
    deleted = [f for f in files if f.parent.name < cutoff and latest[f.stem] != f]
    for f in deleted:
        f.unlink()
    for d in {f.parent for f in deleted}:
        if not any(d.iterdir()):
            d.rmdir()
    return deleted


def _upcoming(rows: list[Show], today: date) -> list[Show]:
    return [r for r in rows if r.date >= today]


def _check(source: Source, rows: list[Show], today: date) -> list[str]:
    warnings = []
    if source.adapter == "llm":
        missing = [r.title for r in rows if not (r.evidence_url and r.evidence_quote)]
        if missing:
            warnings.append(f"{len(missing)} row(s) without evidence")
    prev = _previous_snapshot(source.id, today)
    if prev:
        prev_rows = _upcoming([Show(**r) for r in prev["shows"]], today)
        if prev_rows and len(rows) < len(prev_rows) * DROP_WARN_RATIO:
            warnings.append(f"{len(rows)} upcoming rows, down from {len(prev_rows)} still-upcoming on {prev['run_date']}")
        # Titles are compared as the merge compares them, so "Dalmatian's" vs "Dalmatian’s" isn't a change.
        current = {(merge._norm(r.title), r.date) for r in rows}
        gone = {(r.title, r.date) for r in prev_rows if (merge._norm(r.title), r.date) not in current}
        if gone and len(gone) <= 10:
            warnings.append("no longer listed: " + "; ".join(f"{t} {d}" for t, d in sorted(gone, key=lambda x: x[1])))
        elif gone:
            warnings.append(f"{len(gone)} previously listed performances no longer listed")
    elif not rows:
        warnings.append("returned no upcoming rows")
    return warnings


def run_source(source: Source, ctx: adapters.Context) -> tuple[list[Show], list[str]]:
    rows, meta = adapters.get(source.adapter)(source, ctx)
    excludes = [re.compile(p) for p in source.exclude_titles]
    rows = [r for r in rows if not any(p.search(r.title) for p in excludes)]
    rows = sorted(_upcoming(rows, ctx.today), key=lambda r: (r.date, r.start_time or "", r.title))
    warnings = meta.pop("warnings", []) + _check(source, rows, ctx.today)

    path = _snapshot_path(source.id, ctx.today)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "source_id": source.id,
        "run_date": ctx.today.isoformat(),
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "adapter": source.adapter,
        "meta": meta,
        "warnings": warnings,
        "count": len(rows),
        "shows": [r.model_dump(mode="json") for r in rows],
    }, indent=2, ensure_ascii=False))
    return rows, warnings


def run(config: Config, only: list[str] | None = None, verbose: bool = False) -> int:
    today = datetime.now(ZoneInfo(config.timezone)).date()
    ctx = adapters.Context(today=today, config=config)
    all_rows: list[Show] = []
    failed = 0

    for source in config.sources:
        if only and source.id not in only:
            # Not re-run this time: keep its latest snapshot in the output.
            prev = _previous_snapshot(source.id, date.max)
            if prev:
                all_rows += _upcoming([Show(**r) for r in prev["shows"]], today)
            continue
        try:
            rows, warnings = run_source(source, ctx)
            print(f"{source.id:<16} {len(rows):>4} rows")
        except Exception as e:
            failed += 1
            print(f"{source.id:<16} FAILED {type(e).__name__}: {e}")
            if verbose:
                print(traceback.format_exc().rstrip())
            prev = _previous_snapshot(source.id, today)
            rows = _upcoming([Show(**r) for r in prev["shows"]], today) if prev else []
            warnings = [f"using {len(rows)} rows from the {prev['run_date']} snapshot"] if prev else ["no earlier snapshot to fall back on"]
        for w in warnings:
            print(f"{'':<16} WARN {w}")
        all_rows += rows

    rows = merge.merge(all_rows, {s.id: s.type for s in config.sources})
    pruned = prune_snapshots(today, config.snapshot_retention_days)
    if pruned:
        print(f"pruned {len(pruned)} snapshot(s) older than {config.snapshot_retention_days} days")
    delays = {urlsplit(s.params["url"]).netloc: s.params["crawl_delay"]
              for s in config.sources if s.params.get("crawl_delay") and s.params.get("url")}
    downloaded, image_warnings = images.attach(rows, IMAGES, delays)
    for w in image_warnings:
        print(f"{'':<16} WARN {w}")
    with_image = sum(1 for r in rows if r["image"])
    print(f"images: {with_image}/{len(rows)} performances have one, {downloaded} downloaded this run")
    merge.write_json(rows, OUTPUT, datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    shutil.copyfile(SITE_PAGE, OUTPUT.parent / SITE_PAGE.name)
    print(f"\n{len(rows)} performances -> {OUTPUT.relative_to(ROOT)}; site in {OUTPUT.parent.relative_to(ROOT)}/")
    return 1 if failed else 0
