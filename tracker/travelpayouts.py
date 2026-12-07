"""Aviasales (Travelpayouts) Data API: cached cheapest round-trip fares.

parse_prices() is the only code that knows the response shape.
"""
from __future__ import annotations

import logging
from datetime import date

from .config import Config, next_month
from .http import HttpGet
from .models import Fare

log = logging.getLogger(__name__)
URL = "https://api.travelpayouts.com/aviasales/v3/prices_for_dates"
SITE = "https://www.aviasales.com"


def parse_prices(payload: dict, origin: str, city: str) -> list[Fare]:
    if not isinstance(payload, dict) or not payload.get("success"):
        return []
    fares = []
    for it in payload.get("data") or []:
        try:
            link = it.get("link") or ""
            fares.append(Fare(
                origin=origin,
                city=city,
                origin_airport=it.get("origin_airport") or it.get("origin") or origin,
                dest_airport=it.get("destination_airport") or it.get("destination") or city,
                depart_date=date.fromisoformat(it["departure_at"][:10]),
                return_date=date.fromisoformat(it["return_at"][:10]),
                price=int(round(float(it["price"]))),
                airline=it.get("airline") or "",
                transfers=max(int(it.get("transfers") or 0), int(it.get("return_transfers") or 0)),
                link=SITE + link if link.startswith("/") else link,
            ))
        except (KeyError, TypeError, ValueError):
            continue  # skip malformed rows
    return fares


def fetch_fares(origin: str, city: str, depart_month: str, return_month: str,
                token: str, currency: str, http_get: HttpGet) -> list[Fare]:
    params = {
        "origin": origin, "destination": city,
        "departure_at": depart_month, "return_at": return_month,
        "one_way": "false", "direct": "false", "unique": "false",
        "sorting": "price", "currency": currency.lower(),
        "limit": 1000, "page": 1, "token": token,
    }
    payload = http_get(URL, params)
    if not payload.get("success"):
        log.warning("Travelpayouts %s-%s %s: %s", origin, city, depart_month,
                    payload.get("error", "no success flag"))
    return parse_prices(payload, origin, city)


def scan(cfg: Config, token: str, http_get: HttpGet) -> list[Fare]:
    """All origins x cities x departure months (return in same or next month), filtered."""
    best: dict[str, Fare] = {}
    for origin in cfg.origins:
        for city in cfg.destinations:
            for month in cfg.depart_months():
                for ret_month in (month, next_month(month)):
                    try:
                        fares = fetch_fares(origin, city, month, ret_month, token,
                                            cfg.currency, http_get)
                    except Exception as e:  # one bad route must not kill the run
                        log.warning("Travelpayouts %s-%s %s failed: %s", origin, city, month, e)
                        continue
                    for f in fares:
                        if not (cfg.depart_from <= f.depart_date <= cfg.depart_to):
                            continue
                        if not (cfg.min_stay <= f.stay_days <= cfg.max_stay):
                            continue
                        key = f"{f.origin}-{f.city}-{f.trip_key}"
                        if key not in best or f.price < best[key].price:
                            best[key] = f
    return list(best.values())
