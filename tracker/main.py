"""The daily run: scan → store → find candidates → confirm live → notify."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Callable

from . import db
from .benchmark import Candidate, find_candidates, is_new_deal
from .config import Config
from .http import HttpGet
from .notify import format_alert, format_digest, format_warning
from .serpapi import LiveCheck, confirm
from .travelpayouts import scan

log = logging.getLogger(__name__)
Send = Callable[[str, str], None]


@dataclass
class RunSummary:
    fares: int = 0
    candidates: int = 0
    serp_searches: int = 0
    alerts_sent: int = 0
    emails: int = 0


def run(cfg: Config, db_path: str | Path, today: date, env: dict,
        http_get: HttpGet, send: Send) -> RunSummary:
    token = env.get("TRAVELPAYOUTS_TOKEN")
    if not token:
        raise RuntimeError("TRAVELPAYOUTS_TOKEN is not set")
    serp_key = env.get("SERPAPI_KEY")
    conn = db.open_db(db_path)
    s = RunSummary()

    if db.ensure_settings(conn, f"{cfg.currency}|{cfg.min_stay}|{cfg.max_stay}"):
        log.warning("Currency or stay length changed: price history restarted")

    fares = scan(cfg, token, http_get)
    s.fares = len(fares)
    db.save_daily_best(conn, today, fares)

    cands = find_candidates(conn, cfg, today)
    # Candidates postponed yesterday by the daily cap: still valid if the trip is no dearer.
    seen = {c.fare.route_key for c in cands}
    by_trip = {f.trip_key: f for f in fares}
    for trip, (reason, bench, pct, price) in db.load_pending(conn).items():
        f = by_trip.get(trip)
        if f and f.price <= price and f.route_key not in seen:
            cands.append(Candidate(f, reason, bench, pct))
            seen.add(f.route_key)
    cands = [c for c in cands if is_new_deal(conn, cfg, c.fare)]
    cands.sort(key=lambda c: (c.reason != "below_usual", -(c.pct_below or 0), c.fare.price))
    s.candidates = len(cands)

    deals: list[tuple[Candidate, LiveCheck | None]] = []
    deferred: list[Candidate] = []
    serp_problem: str | None = None if serp_key else "no SerpApi key set"
    for c in cands:
        month_used, day_used = db.serp_used(conn, today)
        if serp_problem or month_used >= cfg.serp_month_cap:
            # No live check possible: only send the strong signal, clearly marked unconfirmed.
            if c.reason == "below_usual":
                deals.append((c, None))
            continue
        if day_used >= cfg.serp_day_cap:
            deferred.append(c)                   # check tomorrow
            continue
        prev = db.last_check_price(conn, c.fare.trip_key)
        if prev is not None and c.fare.price > prev * (1 - cfg.realert_drop):
            continue                             # Google already said "not low" at ~this price
        lc = confirm(c.fare, cfg, serp_key, http_get)
        s.serp_searches += 1
        db.record_serp(conn, today, c.fare, lc.confirmed, lc.live_price, lc.note)
        log.info("Live check %s %s: %s", c.fare.trip_key, c.fare.price, lc.note)
        if lc.confirmed:
            deals.append((c, lc))
        elif lc.error_kind == "transient":
            deferred.append(c)                   # network blip: try again tomorrow
        elif lc.error_kind == "account":
            serp_problem = lc.note               # bad key / quota: stop for this run
            if c.reason == "below_usual":
                deals.append((c, None))

    db.save_pending(conn, today, [(c.fare.trip_key, c.reason, c.benchmark, c.pct_below,
                                   c.fare.price) for c in deferred])
    if serp_problem and serp_key and db.should_warn(conn, "serpapi", today):
        send(*format_warning(f"Google Flights check isn't working — {serp_problem}. "
                             "Deals are being sent unconfirmed until it's fixed"))
        s.emails += 1

    if deals:
        # Confirmed and unconfirmed deals go in separate emails so subjects stay honest.
        for group in ([d for d in deals if d[1]], [d for d in deals if not d[1]]):
            if group:
                send(*format_alert(group, cfg.currency))
                s.emails += 1
        for c, lc in deals:
            db.record_alert(conn, c.fare, today, confirmed=lc is not None)
        s.alerts_sent = len(deals)

    db.record_run(conn, today, s.fares, s.alerts_sent)
    streak = db.empty_streak(conn)
    if streak and (streak == 3 or streak % 7 == 0):
        send(*format_warning(f"not getting prices from Aviasales for {streak} days in a row"))
        s.emails += 1

    if today.weekday() == 0:
        month_used, _ = db.serp_used(conn, today)
        send(*format_digest(today, db.todays_best(conn, today), month_used,
                            cfg.serp_month_cap, cfg.currency))
        s.emails += 1
    conn.close()
    return s
