# ✈️ Asia Flight Price Tracker

Watches round-trip fares **Kuala Lumpur (KUL) / Singapore (SIN) → Japan**
(Tokyo, Osaka, Nagoya, Fukuoka, Sapporo, Okinawa), **Korea** (Seoul, Busan) and
**Taiwan** (Taipei) for departures
**May–August 2027**, stays of **7–14 days**, and messages you on Telegram when a fare is
unusually cheap — confirmed live on Google Flights. Runs free, every morning,
on GitHub.

## How it decides "good time to buy"
1. Every day it reads the cheapest recent fares from Aviasales (free, cached
   from real searches) for every route and month, and saves them.
2. It compares today's cheapest fare per route + month with **your usual price**:
   the median of the last 30 days. A fare **20%+ below usual**, or the **lowest
   ever seen** on that route, becomes a candidate.
3. Each candidate is checked **live on Google Flights** (SerpApi free plan, max
   200 checks/month). You get a message only if the price is still there **and**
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

### 3. Telegram bot (so the tracker can message you)
1. In Telegram, search for **@BotFather** (it has a blue verified tick) and open it.
2. Send `/newbot`. Give it any name (e.g. *My Flight Tracker*), then a username
   that ends in `bot` (e.g. `onion_flights_bot`).
3. BotFather replies with a **token** like `123456789:AAH...`. Copy it.
4. Tap the link to your new bot (`t.me/<your bot username>`), press **Start**, and send it `hi`.
5. In a web browser, open this address with your token pasted in:
   `https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates`
   Find `"chat":{"id":` followed by a number, e.g. `"chat":{"id":987654321`.
   That number is your **chat ID**. (If you see `"result":[]`, send the bot
   another message and refresh.)

### 4. Put it on GitHub
1. Create a free account at <https://github.com>, then a **new private repository**.
2. Upload this whole folder to it (or `git push` it).
3. In the repo: **Settings → Secrets and variables → Actions → New repository secret**.
   Add:

   | Name | Value |
   |---|---|
   | `TRAVELPAYOUTS_TOKEN` | token from step 1 |
   | `SERPAPI_KEY` | key from step 2 |
   | `TELEGRAM_BOT_TOKEN` | bot token from step 3 |
   | `TELEGRAM_CHAT_ID` | chat ID number from step 3 |

4. **Actions** tab → *Track flight prices* → **Run workflow** → choose
   **check**. Within a minute you should get a test message in Telegram, and the log shows sample
   fares and one Google Flights result. If something is wrong, the log says what.
5. That's it — it now runs every day at 08:17 Malaysia time.

## Changing what it watches
Edit `config.toml` (travel dates, stay length, origins, destination cities, currency,
alert thresholds) and commit. Example: switch to Singapore dollars with
`currency = "SGD"`.

Changing the **currency** or **stay length** restarts the price history (old
prices aren't comparable), so alerts pause for about a week while it relearns.

## Good to know
- Prefer email? Leave the Telegram secrets out and add `SMTP_USER`, `SMTP_PASSWORD`
  (a Gmail app password) and optionally `ALERT_TO` instead.
- Aviasales prices are cached from other people's searches: quiet routes or dates
  may have gaps, so a deal there can be missed.
- Always confirm the final price on the booking site before paying.
- Price history lives in `data/prices.db` (SQLite) and is saved back to the repo
  each day.

## For developers
```bash
pip install -r requirements-dev.txt
python -m pytest -q
TRAVELPAYOUTS_TOKEN=... python -m tracker run --dry-run   # prints messages instead of sending
```
