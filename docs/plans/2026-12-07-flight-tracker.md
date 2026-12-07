# Japan Flight Price Tracker Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A daily, free, GitHub-Actions-hosted Python job that scans cached KUL/SIN→Japan round-trip fares, flags unusually cheap ones against its own history, confirms them live on Google Flights (SerpApi free plan), and emails alerts.

**Architecture:** Plain Python package `tracker/`, stdlib only at runtime (urllib, sqlite3, smtplib, tomllib). One SQLite file `data/prices.db` committed back by the workflow. Each API is wrapped by one module whose `parse_*` function is the only place that knows the response shape. All network/email calls are injected so tests run offline.

**Tech Stack:** Python 3.11+, SQLite, pytest (dev only), GitHub Actions.

**Spec:** `docs/design.md`

## Global Constraints
- Origins `KUL`, `SIN`; destinations (city codes) `TYO, OSA, NGO, FUK, SPK, OKA`.
- Departure 2027-05-01 … 2027-08-31 inclusive; stay 7–14 days inclusive; round trip only.
- Currency `MYR` (config).
- Benchmark = median of daily best price over last 30 days, excluding today; needs ≥ 7 prior days.
- Candidate if price ≤ 0.80 × benchmark, or price < every prior daily best (needs ≥ 3 prior days — builder's call to avoid a day-one flood).
- Confirmation: live price ≤ 1.10 × cached price AND (`price_level == "low"` OR live < typical_price_range[0]).
- SerpApi caps: 200/calendar month, 5/day. Month cap hit → send alert marked "unconfirmed – cached price".
- Dedupe per (origin, city, departure month): re-alert only if price ≤ 0.97 × last alerted price.
- Zero runtime dependencies; secrets only from env vars: `TRAVELPAYOUTS_TOKEN`, `SERPAPI_KEY`, `SMTP_USER`, `SMTP_PASSWORD`, `ALERT_TO`.

## Review Focus
1. Travelpayouts error / `success:false` / empty data / network error for one route → that route is skipped, run continues.
2. First days of tracking → no candidates at all (history rules), so no flood of emails or SerpApi spend.
3. Departure on 31 Aug with return in Sept → still found (query return month = departure month and next month).
4. SerpApi returns `{"error": ...}`, no `price_insights`, or no flights → not confirmed, no crash, search still counted.
5. Same cheap fare on consecutive days → exactly one email.

---

### Task 1: Config, models, Travelpayouts client
**Files:** `config.toml`, `tracker/__init__.py`, `tracker/config.py`, `tracker/models.py`, `tracker/travelpayouts.py`, `tests/test_travelpayouts.py`
**Produces:**
- `Config` dataclass + `load_config(path) -> Config` (fields: origins, destinations, depart_from, depart_to: date, min_stay, max_stay, currency, drop_pct=0.20, min_history_days=7, window_days=30, lowest_min_history=3, live_tolerance=0.10, serp_month_cap=200, serp_day_cap=5, realert_drop=0.03, airports: dict[city, list[str]]).
- `Fare(origin, city, origin_airport, dest_airport, depart_date: date, return_date: date, price: int, airline, transfers: int, link)` with `stay_days`, `depart_month` ("YYYY-MM"), `route_key` property.
- `parse_prices(payload: dict) -> list[Fare]`; `fetch_fares(origin, city, depart_month, return_month, token, currency, http_get) -> list[Fare]`; `scan(cfg, token, http_get) -> list[Fare]` (all routes × months, filtered to date range and stay, deduped; failures logged and skipped).
- [ ] Tests: parse sample payload; `success:false` → []; scan filters stay 6/15 out, 7/14 in; return in Sept kept; one route raising → others still returned.
- [ ] Implement; run `pytest -q`; commit.

### Task 2: Storage + benchmark
**Files:** `tracker/db.py`, `tracker/benchmark.py`, `tests/test_benchmark.py`
**Produces:** `open_db(path) -> sqlite3.Connection`; `save_daily_best(conn, day, fares)` (one row per route_key per day, cheapest fare as JSON); `history(conn, route_key, before) -> list[(date, price)]`; `find_candidates(conn, cfg, today) -> list[Candidate]` with `Candidate(fare, reason: "below_usual"|"lowest_ever", benchmark: int|None, pct_below: float|None)`; tables for alerts (`last_alerted(conn, route_key)`, `record_alert`), serp usage (`serp_used(conn, month, day)`, `record_serp`), checks (skip re-confirming same fare unless 3% cheaper), runs (`record_run`, `empty_streak`).
- [ ] Tests: <7 days → no below_usual; 20% rule boundary; lowest_ever needs 3 prior days; dedupe blocks repeat, allows 3% drop.
- [ ] Implement; test; commit.

### Task 3: SerpApi confirmation with quota guard
**Files:** `tracker/serpapi.py`, `tests/test_serpapi.py`
**Produces:** `LiveCheck(confirmed: bool, live_price: int|None, price_level: str|None, typical_range: tuple|None, google_url: str|None, note: str)`; `parse_flights(payload, cached_price, tol) -> LiveCheck`; `confirm(fare, cfg, api_key, http_get) -> LiveCheck`. Request: `engine=google_flights, departure_id=<origin airport>, arrival_id=<dest airport>, outbound_date, return_date, type=1, currency, hl=en`.
- [ ] Tests: low level confirms; typical rejected; live 15% higher rejected; below typical range confirms; error payload / missing insights → not confirmed.
- [ ] Implement; test; commit.

### Task 4: Email + orchestration + CLI
**Files:** `tracker/notify.py`, `tracker/main.py`, `tracker/__main__.py`, `tests/test_main.py`
**Produces:** `format_alert`, `format_digest`, `format_warning` → (subject, body); `send_email(subject, body, env)`; `run(cfg, db_path, today, env, http_get, send) -> RunSummary`; CLI `python -m tracker run [--dry-run]`, `python -m tracker check`.
- [ ] Tests (fake http + fake send): cold start sends nothing; a drop sends one confirmed alert; next day same fare sends nothing; month cap → "unconfirmed" alert; 3 empty runs → warning; Monday → digest.
- [ ] Implement; test; commit.

### Task 5: Workflow + README
**Files:** `.github/workflows/track.yml`, `README.md`, `requirements-dev.txt`, `.gitignore`
- [ ] Daily cron `17 0 * * *` (08:17 Malaysia time) + manual trigger; run tests then `python -m tracker run`; commit `data/prices.db` back.
- [ ] README: step-by-step free signups and secrets.
- [ ] Full `pytest -q` passes; commit.
