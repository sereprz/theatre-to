"""LLM extraction for sources with no structured data, or whose pages need judgement to read.

Claude fetches and searches the web itself (server-side tools) and returns rows through structured
output. Every row must carry evidence: the URL that confirms its date and a short quote from it.

Params:
  start_urls  URLs Claude may begin from. The web fetch tool can only open URLs that appear in the
              conversation or in results it has already seen, so list every known entry point.
  notes       path to this source's notes file (quirks, stale pages, where dates really live)
  effort      optional override of llm.effort in sources.yaml
"""

from pathlib import Path

import anthropic
from pydantic import BaseModel, Field

from ..config import ROOT, Source
from ..schema import Show, Venue
from . import Context

SYSTEM_PROMPT = ROOT / "prompts" / "llm_system.md"
MAX_CONTINUATIONS = 5


class ExtractedShow(BaseModel):
    title: str
    date: str = Field(description="YYYY-MM-DD")
    start_time: str | None = Field(description="HH:MM, 24-hour, local time; null if not published")
    end_time: str | None = Field(description="HH:MM, 24-hour; null unless an end time or running time is published")
    venue_name: str
    venue_address: str | None
    featured: bool = Field(description="true if the source's homepage promotes this run")
    presenter: str | None
    producer: str | None
    url: str | None = Field(description="the source's own page for this show")
    ticket_url: str | None
    image_url: str | None = Field(description="the show's poster or production image: an img src or og:image URL "
                                              "exactly as it appears on the show's page; null if none")
    evidence_url: str = Field(description="page where this date and time were confirmed")
    evidence_quote: str = Field(description="short verbatim text from evidence_url showing the date")


class Extraction(BaseModel):
    shows: list[ExtractedShow]
    notes: str = Field(description="which pages were stale or contradictory, and where each run was verified")


def _tools(llm: dict) -> list[dict]:
    # Kept identical across sources so the cached prefix (tools + system) is reused.
    return [
        {"type": "web_search_20260209", "name": "web_search", "max_uses": llm.get("max_searches", 5)},
        {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": llm.get("max_fetches", 15)},
    ]


def _user_message(source: Source, ctx: Context) -> str:
    notes = (ROOT / source.params["notes"]).read_text()
    urls = "\n".join(f"- {u}" for u in source.params["start_urls"])
    return (
        f"Today is {ctx.today.isoformat()} ({ctx.config.timezone}).\n\n"
        f"Source: {source.id} ({source.type})\n\nStart URLs:\n{urls}\n\n"
        f"Source notes:\n{notes}"
    )


def _to_show(row: ExtractedShow, source: Source) -> Show:
    return Show(
        source_id=source.id,
        title=row.title,
        date=row.date,
        start_time=row.start_time,
        end_time=row.end_time,
        venue=Venue(name=row.venue_name, address=row.venue_address),
        featured=row.featured,
        presenter=row.presenter,
        producer=row.producer,
        url=row.url,
        ticket_url=row.ticket_url,
        image_url=row.image_url,
        evidence_url=row.evidence_url,
        evidence_quote=row.evidence_quote,
    )


def fetch(source: Source, ctx: Context) -> tuple[list[Show], dict]:
    llm = ctx.config.llm
    client = anthropic.Anthropic()
    messages = [{"role": "user", "content": _user_message(source, ctx)}]
    usage = {"input_tokens": 0, "output_tokens": 0, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0,
             "web_search_requests": 0, "web_fetch_requests": 0}
    token_keys = [k for k in usage if k.endswith("_tokens")]

    for _ in range(MAX_CONTINUATIONS + 1):
        response = client.beta.messages.parse(
            model=llm.get("model", "claude-sonnet-5-5"),
            max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",  # on a safety decline, the API re-runs the request on a fallback model
            system=[{"type": "text", "text": SYSTEM_PROMPT.read_text(), "cache_control": {"type": "ephemeral"}}],
            tools=_tools(llm),
            output_config={"effort": source.params.get("effort", llm.get("effort", "high"))},
            output_format=Extraction,
            messages=messages,
            timeout=900,
        )
        for k in token_keys:
            usage[k] += getattr(response.usage, k, None) or 0
        server = getattr(response.usage, "server_tool_use", None)
        for k in ("web_search_requests", "web_fetch_requests"):
            usage[k] += getattr(server, k, None) or 0
        if response.stop_reason != "pause_turn":
            break
        # The server-side tool loop hit its iteration limit; send the turn back and it resumes.
        # Consecutive assistant messages are combined, so every paused segment is kept.
        messages = messages + [{"role": "assistant", "content": response.content}]

    if response.stop_reason == "refusal":
        raise RuntimeError(f"{source.id}: request declined ({response.stop_details})")
    if response.stop_reason != "end_turn" or response.parsed_output is None:
        raise RuntimeError(f"{source.id}: no structured result (stop_reason={response.stop_reason}, request {response._request_id})")

    result = response.parsed_output
    shows = [_to_show(row, source) for row in result.shows]
    return shows, {"model": response.model, "notes": result.notes, "usage": usage, "request_id": response._request_id}
