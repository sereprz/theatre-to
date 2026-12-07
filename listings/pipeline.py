"""Run every source, check its rows against the last run, write the site's shows.json and images.

The last run is the shows.json committed in git. Each performance there lists the sources that
reported it, so it doubles as every source's previous rows: the fallback when a source fails or
isn't re-run, and the baseline for spotting performances that disappeared.
"""

import json
import re
import traceback
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from . import adapters, images, merge
from .config import ROOT, Config, Source
from .schema import Show

SITE = ROOT / "site"  # the static website: index.html, shows.json, images/
OUTPUT = SITE / "shows.json"
IMAGES = SITE / "images"
DROP_WARN_RATIO = 0.5  # warn when a source returns under half of last run's upcoming rows


def previous_rows(path: Path = OUTPUT) -> tuple[dict[str, list[Show]], str | None]:
    """({source_id: rows}, run date) from the last shows.json, or ({}, None) if there is none."""
    if not path.exists():
        return {}, None
    data = json.loads(path.read_text())
    by_source: dict[str, list[Show]] = defaultdict(list)
    for row in data["shows"]:
        fields = {k: v for k, v in row.items() if k in Show.model_fields and k != "source_id"}
        for source_id in row.get("sources") or []:
            by_source[source_id].append(Show(source_id=source_id, **fields))
    return dict(by_source), (data.get("generated_at") or "")[:10] or None


def _upcoming(rows: list[Show], today: date) -> list[Show]:
    return [r for r in rows if r.date >= today]


def check(source: Source, rows: list[Show], prev_rows: list[Show] | None, prev_date: str | None) -> list[str]:
    """prev_rows: this source's still-upcoming rows from the last run, or None if it has none."""
    warnings = []
    if source.adapter == "llm":
        missing = [r.title for r in rows if not (r.evidence_url and r.evidence_quote)]
        if missing:
            warnings.append(f"{len(missing)} row(s) without evidence")
    if prev_rows:
        if len(rows) < len(prev_rows) * DROP_WARN_RATIO:
            warnings.append(f"{len(rows)} upcoming rows, down from {len(prev_rows)} still-upcoming on {prev_date}")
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


def run_source(source: Source, ctx: adapters.Context) -> tuple[list[Show], dict]:
    rows, meta = adapters.get(source.adapter)(source, ctx)
    excludes = [re.compile(p) for p in source.exclude_titles]
    rows = [r for r in rows if not any(p.search(r.title) for p in excludes)]
    return sorted(_upcoming(rows, ctx.today), key=lambda r: (r.date, r.start_time or "", r.title)), meta


def run(config: Config, only: list[str] | None = None, verbose: bool = False) -> int:
    today = datetime.now(ZoneInfo(config.timezone)).date()
    ctx = adapters.Context(today=today, config=config)
    prev, prev_date = previous_rows()
    all_rows: list[Show] = []
    failed = 0

    for source in config.sources:
        prev_rows = _upcoming(prev.get(source.id, []), today)
        if only and source.id not in only:
            all_rows += prev_rows  # not re-run this time: keep last run's rows
            continue
        try:
            rows, meta = run_source(source, ctx)
            warnings = meta.pop("warnings", []) + check(source, rows, prev_rows, prev_date)
            print(f"{source.id:<16} {len(rows):>4} rows")
            if verbose and meta:
                print(f"{'':<16} meta {json.dumps(meta, ensure_ascii=False)}")
        except Exception as e:
            failed += 1
            print(f"{source.id:<16} FAILED {type(e).__name__}: {e}")
            if verbose:
                print(traceback.format_exc().rstrip())
            rows = prev_rows
            warnings = [f"using {len(rows)} rows from the {prev_date} run" if prev_date else "no earlier run to fall back on"]
        for w in warnings:
            print(f"{'':<16} WARN {w}")
        all_rows += rows

    rows = merge.merge(all_rows, {s.id: s.type for s in config.sources})
    delays = {urlsplit(s.params["url"]).netloc: s.params["crawl_delay"]
              for s in config.sources if s.params.get("crawl_delay") and s.params.get("url")}
    downloaded, image_warnings = images.attach(rows, IMAGES, delays)
    for w in image_warnings:
        print(f"{'':<16} WARN {w}")
    with_image = sum(1 for r in rows if r["image"])
    print(f"images: {with_image}/{len(rows)} performances have one, {downloaded} downloaded this run")
    merge.write_json(rows, OUTPUT, datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    print(f"\n{len(rows)} performances -> {OUTPUT.relative_to(ROOT)}")
    return 1 if failed else 0
