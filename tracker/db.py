"""SQLite storage. One small file, committed back to the repo by the workflow."""
from __future__ import annotations

import json
import sqlite3
from datetime import date
from pathlib import Path

from .models import Fare

SCHEMA = """
CREATE TABLE IF NOT EXISTS daily_best (
    day TEXT NOT NULL, route_key TEXT NOT NULL, price INTEGER NOT NULL, fare TEXT NOT NULL,
    PRIMARY KEY (day, route_key));
CREATE TABLE IF NOT EXISTS alerts (
    route_key TEXT PRIMARY KEY, price INTEGER NOT NULL, day TEXT NOT NULL, confirmed INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS serp_log (
    day TEXT NOT NULL, trip_key TEXT NOT NULL, cached_price INTEGER NOT NULL,
    confirmed INTEGER NOT NULL, live_price INTEGER, note TEXT);
CREATE TABLE IF NOT EXISTS runs (
    day TEXT PRIMARY KEY, fares INTEGER NOT NULL, alerts INTEGER NOT NULL);
"""


def open_db(path: str | Path) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.executescript(SCHEMA)
    return conn


def save_daily_best(conn: sqlite3.Connection, day: date, fares: list[Fare]) -> None:
    best: dict[str, Fare] = {}
    for f in fares:
        if f.route_key not in best or f.price < best[f.route_key].price:
            best[f.route_key] = f
    with conn:
        for key, f in best.items():
            conn.execute("INSERT OR REPLACE INTO daily_best VALUES (?,?,?,?)",
                         (day.isoformat(), key, f.price, json.dumps(f.to_dict())))


def todays_best(conn: sqlite3.Connection, day: date) -> list[Fare]:
    rows = conn.execute("SELECT fare FROM daily_best WHERE day=? ORDER BY price",
                        (day.isoformat(),)).fetchall()
    return [Fare.from_dict(json.loads(r[0])) for r in rows]


def history(conn: sqlite3.Connection, route_key: str, before: date) -> list[tuple[date, int]]:
    rows = conn.execute("SELECT day, price FROM daily_best WHERE route_key=? AND day<? ORDER BY day",
                        (route_key, before.isoformat())).fetchall()
    return [(date.fromisoformat(d), p) for d, p in rows]


def last_alerted(conn: sqlite3.Connection, route_key: str) -> int | None:
    row = conn.execute("SELECT price FROM alerts WHERE route_key=?", (route_key,)).fetchone()
    return row[0] if row else None


def record_alert(conn: sqlite3.Connection, fare: Fare, day: date, confirmed: bool) -> None:
    with conn:
        conn.execute("INSERT OR REPLACE INTO alerts VALUES (?,?,?,?)",
                     (fare.route_key, fare.price, day.isoformat(), int(confirmed)))


def serp_used(conn: sqlite3.Connection, day: date) -> tuple[int, int]:
    """(searches this calendar month, searches today)."""
    month = conn.execute("SELECT COUNT(*) FROM serp_log WHERE substr(day,1,7)=?",
                         (day.strftime("%Y-%m"),)).fetchone()[0]
    today = conn.execute("SELECT COUNT(*) FROM serp_log WHERE day=?", (day.isoformat(),)).fetchone()[0]
    return month, today


def record_serp(conn: sqlite3.Connection, day: date, fare: Fare, confirmed: bool,
                live_price: int | None, note: str) -> None:
    with conn:
        conn.execute("INSERT INTO serp_log VALUES (?,?,?,?,?,?)",
                     (day.isoformat(), fare.trip_key, fare.price, int(confirmed), live_price, note))


def last_check_price(conn: sqlite3.Connection, trip_key: str) -> int | None:
    row = conn.execute("SELECT MIN(cached_price) FROM serp_log WHERE trip_key=?", (trip_key,)).fetchone()
    return row[0]


def record_run(conn: sqlite3.Connection, day: date, fares: int, alerts: int) -> None:
    with conn:
        conn.execute("INSERT OR REPLACE INTO runs VALUES (?,?,?)", (day.isoformat(), fares, alerts))


def empty_streak(conn: sqlite3.Connection) -> int:
    streak = 0
    for (n,) in conn.execute("SELECT fares FROM runs ORDER BY day DESC"):
        if n:
            break
        streak += 1
    return streak
