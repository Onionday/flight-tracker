"""The daily run: scan → store → find candidates → confirm live → email."""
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

    fares = scan(cfg, token, http_get)
    s.fares = len(fares)
    db.save_daily_best(conn, today, fares)

    cands = [c for c in find_candidates(conn, cfg, today) if is_new_deal(conn, cfg, c.fare)]
    cands.sort(key=lambda c: -(c.pct_below or 0))
    s.candidates = len(cands)

    deals: list[tuple[Candidate, LiveCheck | None]] = []
    for c in cands:
        month_used, day_used = db.serp_used(conn, today)
        if not serp_key or month_used >= cfg.serp_month_cap:
            deals.append((c, None))              # free quota gone: send unconfirmed
            continue
        if day_used >= cfg.serp_day_cap:
            continue                             # try again tomorrow if still cheap
        prev = db.last_check_price(conn, c.fare.trip_key)
        if prev is not None and c.fare.price > prev * (1 - cfg.realert_drop):
            continue                             # already checked this trip at ~this price
        lc = confirm(c.fare, cfg, serp_key, http_get)
        s.serp_searches += 1
        db.record_serp(conn, today, c.fare, lc.confirmed, lc.live_price, lc.note)
        log.info("Live check %s %s: %s", c.fare.trip_key, c.fare.price, lc.note)
        if lc.confirmed:
            deals.append((c, lc))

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
