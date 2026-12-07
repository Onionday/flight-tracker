# Japan Flight Price Tracker — Design

_2026-12-07 · v2 (hybrid, free plans only)_

## Why
Watch round-trip fares from Kuala Lumpur or Singapore to Japan for a summer 2027 trip,
and get told when a fare is clearly cheaper than normal — a good time to buy — without
checking flight sites by hand. Must cost nothing to run.

## Goals
- Track round trips **KUL or SIN → any Japan airport**, departing **1 May – 31 Aug 2027**,
  staying **7–14 days**.
- Check once a day, automatically, with no computer left on.
- Email an alert only when a fare is well below the usual price **and** confirmed live.
- Keep a price history so the "usual price" gets more reliable over time.

## Non-goals
- Booking tickets.
- Other origins, destinations or one-way trips (config makes them easy to add later).
- A website or app UI.

## Anti-goals (would be a failure even if it "works")
- **Spam:** emailing the same deal every day, or alerts for "deals" that are only a few % off.
- **Any cost:** paid plans, credit cards on file, paid hosting. Must never exceed a free quota.
- **Silent failure:** the job breaking for weeks without you knowing.

## Approaches considered
| | Approach | Trade-off |
|---|---|---|
| A | Travelpayouts (Aviasales) Data API only | Free, full coverage, but cached prices (may be stale). |
| B | SerpApi Google Flights only | Live + Google's "typical range", but the free 250 searches/month can't cover all routes and dates. |
| **C ✅ chosen** | **Hybrid: A finds candidates daily, B confirms them live — both on free plans** | Full coverage + live confirmation + fewer false alarms. Two free signups; slightly more to build. |

Chosen: **C**, because the user wants live accuracy at zero cost. Others rejected:
Duffel (search only free alongside ticket sales), self-scraping Google Flights
(against terms, fragile), Amadeus self-service (shut down July 2026).

## How it works
1. **Daily job** (GitHub Actions, scheduled, free) runs a Python script.
2. **Scan (free, cached):** for each origin (KUL, SIN) × Japan city (TYO, OSA, NGO, FUK,
   SPK, OKA) × departure month (2027-05 … 2027-08), call Travelpayouts
   `prices_for_dates` (round trip, cheapest first). ≈ 48 requests/day.
3. **Filter:** keep fares whose stay is 7–14 days and departure is in range.
4. **Store:** append every fare seen today to a SQLite file kept in the repo
   (the job commits it back), tagged with the date observed.
5. **Benchmark** per route + departure month: **median of the daily cheapest fare over
   the last 30 days**.
6. **Candidate** when either:
   - today's best fare is **≥ 20% below the benchmark** (needs ≥ 7 days of history), or
   - it is the **lowest fare ever seen** on that route since tracking began
     (covers the first weeks before the benchmark is solid).
7. **Confirm (free, live):** for each candidate, cheapest first, run **one SerpApi Google
   Flights search** for those exact airports and dates with price insights. Read the live
   lowest price, Google's `typical_price_range` and `price_level` (low / typical / high).
8. **Alert rule:** email only if the live price is still within ~10% of the cached one
   **and** Google rates it `low` (or it is below Google's typical range). Candidates that
   fail are logged, not emailed.
9. **Free-quota guard:** hard cap **200 SerpApi searches per calendar month**
   (free plan is 250), and at most **5 per day**, so the budget lasts the month.
   Count is stored in the database. If the budget runs out, fall back to sending A-only
   alerts clearly marked **"unconfirmed – cached price"**. No credit card is ever added.
10. **De-duplicate:** don't re-confirm or re-send the same deal unless its price drops further.
11. **Email** (Gmail SMTP with an app password, stored as a GitHub secret): route, dates,
    stay length, live price, % below our usual price, Google's typical range,
    and links to Google Flights and Aviasales to book.
12. **Health:** if the job fails or the scan returns nothing for 3 days running, email a warning.

## Builder's calls (made by Claude; easy to change in `config.yaml`)
- Language: Python 3, SQLite, no server.
- Currency: **MYR** (switchable to SGD).
- Japan city codes listed above; extra airports can be added.
- Thresholds: 20% below median, 7-day minimum history, 30-day window, 10% live-vs-cached tolerance.
- SerpApi caps: 200/month, 5/day.
- A short **weekly digest** (cheapest current fare per route + SerpApi searches used),
  so you can see it's alive.

## Setup the user does once (all free)
1. Travelpayouts account → join the Aviasales program → copy API token.
2. SerpApi free account → copy API key (no card).
3. Gmail app password (or another email's SMTP details).
4. GitHub account; put the three secrets in the repo's Secrets.

## Known limitations
- The daily scan only sees fares Aviasales users have recently searched, so a deal on a quiet
  route or date can be missed entirely; live confirmation can't fix what the scan never finds.
- The "usual price" is rough for the first ~2 weeks.
- Free-plan terms (Travelpayouts, SerpApi, GitHub Actions) can change; the quota guard protects
  against overspending but not against a provider removing its free plan.
