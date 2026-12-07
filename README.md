# theatre listings

Collects upcoming shows from venue and company websites into one JSON file, `site/shows.json`,
with one entry per performance, and publishes them as a static website on GitHub Pages.

`site/` is the whole website: `index.html`, `shows.json` and `images/`, all in git.

```
uv run --env-file .env python -m listings              # run every source
uv run --env-file .env python -m listings rockbottom   # re-run one source; the others keep their rows from site/shows.json
uv run --env-file .env python -m listings -v           # also print each adapter's debug info (LLM notes, token usage)
uv run pytest
python3 -m http.server -d site                         # preview at http://localhost:8000
```

Opening `site/index.html` straight from disk shows the page's sample data instead, because browsers
block `fetch` on `file://` pages.

The LLM sources need an Anthropic API key: `cp .env.example .env` and fill in
`ANTHROPIC_API_KEY` (`.env` is git-ignored).

## Deployment

- `.github/workflows/update.yml` runs every source daily (10:00 UTC) and on demand from the Actions
  tab. It commits `site/` when anything changed, so `git log site/shows.json` is the listings
  history, then deploys. If a source failed, the run still commits and deploys with that source's
  previous rows, then fails so GitHub emails you.
- `.github/workflows/pages.yml` deploys `site/` to GitHub Pages. It also runs when you push a change
  under `site/`, such as an edit to `index.html`.
- Setup: the repository secret `ANTHROPIC_API_KEY`, and Settings → Pages → Source set to
  "GitHub Actions".

## How it works

1. Each source in `sources.yaml` names an **adapter**, the code that reads that kind of site.
2. The adapter returns `Show` rows (`listings/schema.py`). The pipeline drops rows matching the
   source's `exclude_titles` and anything already past.
3. The rows are compared with that source's rows in the last `site/shows.json` (each performance
   there lists the sources that reported it). A sharp drop in count, performances that disappeared,
   or LLM rows with no evidence print a `WARN`.
4. If a source fails, its upcoming rows from the last `shows.json` are used instead, and the run
   exits 1.
5. All rows are merged: the same performance (date + time + venue + title, normalized) reported by
   two sources becomes one row. The venue's row wins, and gaps are filled from the others.
6. Each show's image (`image_url`, where the source has one) is downloaded once into `site/images/`
   and referenced from `shows.json` as `image`. Images no current show uses are deleted.

## Adapters

Scrapers first. Use the LLM only where a site has no structured data or needs judgement to read.
Add an adapter only when a real source needs it.

| adapter | for | used by |
|---|---|---|
| `squarespace` | Squarespace events collections via `?format=json` | sweetaction |
| `events_calendar` | WordPress sites with The Events Calendar plugin, via its REST API | factory |
| `red61` | Red61 box offices: each event page's `data-performances` JSON | coalmine |
| `theatrecentre` | theatrecentre.org: What's On cards for each run, then each event page's "Performance Dates" list | theatrecentre |
| `citadel` | citadelcie.com: WP REST API for the season's events, then each event page's dates block | citadel |
| `llm` | anything else: Claude with web search/fetch and structured output, guided by a notes file in `sources/` | rockbottom |

The `llm` adapter needs Anthropic API credentials (`ANTHROPIC_API_KEY`, or a profile from
`ant auth login`). Model and effort are set under `llm:` in `sources.yaml`. The shared rules are in
`prompts/llm_system.md`, and each source's quirks go in its own `sources/<id>.md`.

## Adding a source

1. Find out what the site runs on. View source and look for Squarespace, Wix, WordPress or a
   ticketing embed, and for `application/ld+json` event markup.
2. If an existing adapter fits, add a `sources.yaml` entry and run that source.
3. If not, start with `adapter: llm` and a notes file. Write a scraper once the source proves
   worth it: costly to run, results that drift between runs, or a feed worth reading exactly.
4. Run it twice with `-v` and check its rows in `site/shows.json` by hand before trusting it.

## Known limits

- Dedupe needs titles to match after normalizing (case, punctuation and apostrophes are ignored).
  "Sex Dalmatian's Hot Holiday Spectacular" and "Hot Holiday Spectacular" would not merge.
- A scraper that finds a date range without times (a festival whose programme isn't out yet) lists
  nothing for it and prints a `WARN`. It's picked up on a later run once times are published.
- A failing source's fallback rows come from the merged `shows.json`, so where another source
  reported the same performance, they carry the winning row's details rather than the failed
  source's own.
- Images are committed, so the repository grows by each new show's image (deleted images stay in
  git history).
- `archive/` holds the one-off JSON files and prompts this project started from.
