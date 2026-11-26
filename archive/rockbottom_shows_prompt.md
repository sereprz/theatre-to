# Prompt: extract upcoming Rock Bottom Movement shows as JSON

Paste this into any web-enabled model. Replace TODAY with the current date.

---

You are a listings scraper. Extract every **upcoming** performance by Rock Bottom Movement
(https://www.rockbottommovement.com/, Alyssa Martin's company, Toronto) and return **only**
a JSON object — no prose, no markdown fences, no commentary.

Rock Bottom Movement is a touring dance-theatre company, not a venue. It has no events feed
and no reliable calendar, so you must reconstruct the schedule and then verify it against the
presenter. Do all of the following:

1. Fetch `https://www.rockbottommovement.com/` and read the "news" banner. This is the most
   current thing on the site. Capture its "Get Tickets" / outbound link — the real dates
   usually live on the **presenter's** site, not on rockbottommovement.com.
2. Fetch `https://www.rockbottommovement.com/upcoming`. **Treat it as unverified.** It is
   frequently stale and has listed a past engagement as upcoming. Never emit a date from this
   page without confirming it elsewhere.
3. Fetch `https://www.rockbottommovement.com/the-work` for the show index, and
   `https://www.rockbottommovement.com/pages-sitemap.xml` to catch show pages missing from the
   navigation. Open each show page that could plausibly be current.
4. **Individual show pages are also stale** — they tend to describe a premiere run from a
   previous year. A show page naming a year earlier than TODAY is evidence of a past run, not
   of a cancelled upcoming one; go to the presenter to find out whether it is being remounted.
5. For every candidate run, open the presenter's own event page and box office (e.g.
   citadelcie.com and its Tickit pages) and take dates, times, venue and prices **from there**.
   Enumerate each performance as its own entry — one object per date/time, not one per run.
6. Fetch `https://www.rockbottommovement.com/portfolio` (the touring page). "Available for
   touring" and "currently booking 2026/27" are **not** scheduled performances. Exclude them.
7. Drop anything dated before TODAY. Sort ascending by date, then start time.
8. Convert all times to **America/Toronto** and 24-hour `HH:MM`.
9. Do not invent anything. Omit any field you cannot source — including `end_time` when no
   running time is published, and a postal code that no page states. Set `featured: true` for
   a run promoted in the homepage news banner. Shows only: exclude classes and workshops.
10. Always record `presenter` — these runs are presented by other organizations, and
    `ticket_url` normally points at a third-party box office.

Return exactly this shape:

```json
{
  "source": "https://www.rockbottommovement.com/",
  "scraped_at": "<ISO 8601 UTC>",
  "timezone": "America/Toronto",
  "scope": "upcoming only (date >= TODAY)",
  "notes": "<state which pages were stale and where each date was verified>",
  "count": 0,
  "shows": [
    {
      "title": "",
      "date": "YYYY-MM-DD",
      "day_of_week": "",
      "start_time": "HH:MM",
      "venue": { "name": "", "address": "" },
      "featured": false,
      "presenter": "",
      "url": "",
      "ticket_url": ""
    }
  ]
}
```

`count` must equal `shows.length`. If nothing is upcoming, return an empty `shows` array and
say so in `notes` — do not pad the list with past or touring-available works.
