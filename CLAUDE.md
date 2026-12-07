# Flight price tracker — notes for Claude

## How the owner wants changes delivered
- **Commit and push directly to `main`. Do not open pull requests** — the owner does not
  want to review/merge them. Do not create feature branches unless asked.
- Before pushing: run `python -m pytest -q` and make sure it passes.
- A bot commits `data/prices.db` every day, so always `git pull --rebase` before `git push`.
- Never force-push `main`. Never commit secrets (tokens/keys live in GitHub Actions secrets).
- The owner is not a programmer: explain results in plain language, not jargon.

## What this is
Daily GitHub Actions job (`.github/workflows/track.yml`, ~08:17 Malaysia time) that tracks
round-trip fares from KUL/SIN to Japan, Korea and Taiwan (cities in `config.toml`),
departing May–Aug 2027, 7–14 day stays, in MYR, and sends Telegram alerts for unusually
cheap fares.

Pipeline (`tracker/main.py`):
1. `travelpayouts.py` — free Aviasales Data API (cached fares), every origin × city × month.
2. `db.py` — SQLite `data/prices.db`; daily best fare per route+month.
3. `benchmark.py` — candidate if ≥20% below 30-day median (needs 7 days) or ≥5% below
   lowest ever (needs 3 days).
4. `serpapi.py` — live Google Flights check (SerpApi **free plan**, capped 200/month, 5/day);
   alert only if Google rates it "low". Bad key/quota → unconfirmed alerts + warning.
5. `notify.py` — Telegram (preferred) or email; weekly digest on Mondays; health warnings.

Settings live in `config.toml`. Changing currency or stay length resets history (by design).
Design: `docs/design.md`. The owner wants it to stay **free** — no paid APIs or plans.

## Commands
- `python -m pytest -q` — tests (stdlib only; pytest is the only dev dependency)
- `python -m tracker run --dry-run` — prints messages instead of sending (needs `TRAVELPAYOUTS_TOKEN`)
- Actions → *Track flight prices* → Run workflow → `check` — live setup test
