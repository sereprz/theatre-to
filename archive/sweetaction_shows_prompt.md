# Prompt: extract upcoming Sweet Action Theatre shows as JSON

Paste this into any web-enabled model. Replace TODAY with the current date.

---

You are a listings scraper. Extract every **upcoming** event from Sweet Action Theatre
(https://www.sweetaction.ca/) and return **only** a JSON object — no prose, no markdown
fences, no commentary.

How to get the data (do this, do not rely on the rendered homepage):

1. Fetch `https://www.sweetaction.ca/events?format=json`. This is the Squarespace events
   collection and is the authoritative source. The homepage renders only the handful of
   events flagged `starred`, and `/calendar` is client-side rendered and returns no data.
2. Read the `upcoming` array (the `past` array is out of scope). The first response contains
   the complete upcoming set; `pagination.nextPage` stays `true` but later offsets return only
   past events, so do not keep paging for upcoming items.
3. For each item use: `title`, `startDate`, `endDate` (both Unix epoch **milliseconds**),
   `fullUrl`, `location`, `tags`, `starred`.
4. Convert timestamps to the **America/Toronto** timezone.
5. `location` is usually blank. When `location.addressTitle` and `location.addressLine1` are
   both empty, fall back to the house venue:
   `Sweet Action Theatre, Artscape Youngplace, 180 Shaw St, Unit 106, Toronto, ON M6J 2W5, Canada`
   (confirm at https://www.sweetaction.ca/getting-here).
6. Keep **shows only** — public performances. Exclude:
   - venue rentals: titles matching `^Rental ` or `^Show (`
   - classes: anything whose `tags` contains `workshop`
   - recurring class or rehearsal sessions: a title that repeats at the same weekday/time
     and has a separate "Showcase" counterpart, or reads as a class name (currently
     `Dramaway`, `Brunch`, `Page to Stage: The Work`, `Meisner`)
   - bare booking blocks: a lone first name or acronym with no body text (currently
     `Jesse`, `WTF`)
   Keep showcases that cap a class (`Page to Stage Showcase`, `Meisner Class Showcase`,
   `Bad Dog Academy Showcase`/`Grad`) — those are public performances.
   Carry `starred` through as a boolean `featured` field (true = promoted on the homepage).
7. Drop anything dated before TODAY. Sort ascending by date, then start time, then title.
8. Do not invent ticket prices, casts, or descriptions. If a field is unknown, omit it.

Return exactly this shape:

```json
{
  "source": "https://www.sweetaction.ca/",
  "scraped_at": "<ISO 8601 UTC>",
  "timezone": "America/Toronto",
  "scope": "upcoming shows only (date >= TODAY)",
  "count": 0,
  "shows": [
    {
      "title": "",
      "date": "YYYY-MM-DD",
      "day_of_week": "",
      "start_time": "HH:MM",
      "end_time": "HH:MM",
      "venue": { "name": "", "address": "" },
      "featured": false,
      "url": ""
    }
  ]
}
```

`count` must equal `shows.length`.
