"""The one row format every adapter produces: one row per performance."""

from datetime import date

from pydantic import BaseModel, Field

HHMM = r"^([01]\d|2[0-3]):[0-5]\d$"


class Venue(BaseModel):
    name: str
    address: str | None = None


class Show(BaseModel):
    source_id: str
    title: str
    date: date
    start_time: str | None = Field(default=None, pattern=HHMM)
    end_time: str | None = Field(default=None, pattern=HHMM)
    venue: Venue
    featured: bool = False
    presenter: str | None = None
    producer: str | None = None
    url: str | None = None
    ticket_url: str | None = None
    image_url: str | None = None  # the show's poster or production image, on the source's site
    # Required on LLM-extracted rows: the page a date was confirmed on, and the text that shows it.
    evidence_url: str | None = None
    evidence_quote: str | None = None
