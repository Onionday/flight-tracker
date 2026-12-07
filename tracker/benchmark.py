"""Is today's fare unusually cheap compared with our own history?"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta
from statistics import median

from .config import Config
from .db import history, last_alerted, todays_best
from .models import Fare


@dataclass(frozen=True)
class Candidate:
    fare: Fare
    reason: str                 # "below_usual" | "lowest_ever"
    benchmark: int | None       # usual price (30-day median), if any history
    pct_below: float | None     # how far below the usual price, 0.25 = 25%


def find_candidates(conn: sqlite3.Connection, cfg: Config, today: date) -> list[Candidate]:
    out = []
    window_start = today - timedelta(days=cfg.window_days)
    for f in todays_best(conn, today):
        past = history(conn, f.route_key, today)
        if not past:
            continue
        recent = [p for d, p in past if d >= window_start]
        bench = int(round(median(recent))) if recent else None
        pct = (bench - f.price) / bench if bench else None
        if (bench and len(recent) >= cfg.min_history_days
                and f.price <= bench * (1 - cfg.drop_pct) + 1e-9):
            out.append(Candidate(f, "below_usual", bench, pct))
        elif len(past) >= cfg.lowest_min_history and f.price <= min(p for _, p in past) * (1 - cfg.lowest_margin) + 1e-9:
            out.append(Candidate(f, "lowest_ever", bench, pct))
    return out


def is_new_deal(conn: sqlite3.Connection, cfg: Config, fare: Fare) -> bool:
    prev = last_alerted(conn, fare.route_key)
    return prev is None or fare.price <= prev * (1 - cfg.realert_drop) + 1e-9
