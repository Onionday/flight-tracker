# ✈️ Japan Flight Price Tracker

Watches round-trip fares **Kuala Lumpur (KUL) / Singapore (SIN) → Japan**
(Tokyo, Osaka, Nagoya, Fukuoka, Sapporo, Okinawa) for departures
**May–August 2027**, stays of **7–14 days**, and emails you when a fare is
unusually cheap — confirmed live on Google Flights. Runs free, every morning,
on GitHub.

## How it decides "good time to buy"
1. Every day it reads the cheapest recent fares from Aviasales (free, cached
   from real searches) for every route and month, and saves them.
2. It compares today's cheapest fare per route + month with **your usual price**:
   the median of the last 30 days. A fare **20%+ below usual**, or the **lowest
   ever seen** on that route, becomes a candidate.
3. Each candidate is checked **live on Google Flights** (SerpApi free plan, max
   200 checks/month). You get an email only if the price is still there **and**
   Google also rates it **low**.
4. You won't get the same deal twice unless it gets 3%+ cheaper.

Expect few or no alerts for the first ~1–2 weeks while it learns normal prices.
Every Monday you get a short summary so you know it's alive.

## One-time setup (all free, ~20 minutes)

### 1. Aviasales price data (Travelpayouts)
1. Sign up at <https://www.travelpayouts.com>.
2. In **Programs**, find **Aviasales** and join it.
3. Go to **Profile → API token** (sometimes under *Tools → API*) and copy the token.

### 2. Google Flights live check (SerpApi)
1. Sign up at <https://serpapi.com> — the **Free plan** (250 searches/month), no card.
2. Copy your **API key** from the dashboard.
   (Skip this and alerts still work, but are marked *unconfirmed*.)

### 3. Gmail app password (so the tracker can email you)
1. Your Google account needs **2-Step Verification** on.
2. Go to <https://myaccount.google.com/apppasswords>, create one named
   "flight tracker", and copy the 16-character password.

### 4. Put it on GitHub
1. Create a free account at <https://github.com>, then a **new private repository**.
2. Upload this whole folder to it (or `git push` it).
3. In the repo: **Settings → Secrets and variables → Actions → New repository secret**.
   Add:

   | Name | Value |
   |---|---|
   | `TRAVELPAYOUTS_TOKEN` | token from step 1 |
   | `SERPAPI_KEY` | key from step 2 |
   | `SMTP_USER` | your Gmail address |
   | `SMTP_PASSWORD` | app password from step 3 |
   | `ALERT_TO` | (optional) where alerts go; defaults to `SMTP_USER` |

4. **Actions** tab → *Track Japan flight prices* → **Run workflow** → choose
   **check**. Within a minute you should get a test email, and the log shows sample
   fares and one Google Flights result. If something is wrong, the log says what.
5. That's it — it now runs every day at 08:17 Malaysia time.

## Changing what it watches
Edit `config.toml` (travel dates, stay length, origins, Japan cities, currency,
alert thresholds) and commit. Example: switch to Singapore dollars with
`currency = "SGD"`.

Changing the **currency** or **stay length** restarts the price history (old
prices aren't comparable), so alerts pause for about a week while it relearns.

## Good to know
- Aviasales prices are cached from other people's searches: quiet routes or dates
  may have gaps, so a deal there can be missed.
- Always confirm the final price on the booking site before paying.
- Price history lives in `data/prices.db` (SQLite) and is saved back to the repo
  each day.

## For developers
```bash
pip install -r requirements-dev.txt
python -m pytest -q
TRAVELPAYOUTS_TOKEN=... python -m tracker run --dry-run   # prints emails instead of sending
```
