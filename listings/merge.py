"""Combine rows from every source, collapse duplicates, write the JSON for the website."""

import json
import re
import unicodedata
from pathlib import Path

from .schema import Show

FIELDS = [
    "date", "start_time", "end_time", "title", "venue", "presenter", "producer", "featured",
    "url", "ticket_url", "image", "image_url", "sources", "evidence_url",
]
SOURCE_TYPE_ORDER = {"venue": 0, "presenter": 1, "company": 2}


def _norm(text: str) -> str:
    text = re.sub(r"['\u2018\u2019]", "", text)  # Dalmatian's / Dalmatian’s -> dalmatians
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    text = re.sub(r"^the ", "", re.sub(r"\s+", " ", text).strip())
    return text


def key(show: Show) -> tuple:
    return (show.date, show.start_time, _norm(show.venue.name), _norm(show.title))


def merge(shows: list[Show], source_types: dict[str, str]) -> list[dict]:
    """One dict per performance. When sources collide, the venue's row wins and gaps are filled from
    the others: venues usually have the accurate time, companies the credits."""
    ordered = sorted(shows, key=lambda s: SOURCE_TYPE_ORDER.get(source_types.get(s.source_id), 9))
    merged: dict[tuple, dict] = {}
    for show in ordered:
        row = show.model_dump(mode="json")
        k = key(show)
        if k not in merged:
            row["sources"] = [show.source_id]
            merged[k] = row
            continue
        kept = merged[k]
        kept["sources"].append(show.source_id)
        kept["featured"] = kept["featured"] or row["featured"]
        for field, value in row.items():
            if kept.get(field) in (None, "") and value not in (None, ""):
                kept[field] = value
    return sorted(merged.values(), key=lambda r: (r["date"], r["start_time"] or "", r["venue"]["name"], r["title"]))


def write_json(rows: list[dict], path: Path, generated_at: str) -> None:
    """Write the merged performances for the website: one object per performance, venue nested."""
    shows = [{c: r.get(c) for c in FIELDS} for r in rows]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"generated_at": generated_at, "count": len(shows), "shows": shows},
                               indent=2, ensure_ascii=False) + "\n")
