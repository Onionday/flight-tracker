"""Live check of one exact trip on Google Flights via SerpApi (free plan).

parse_flights() is the only code that knows the response shape.
"""
from __future__ import annotations

from dataclasses import dataclass

from .config import Config
from .http import HttpGet
from .models import Fare

URL = "https://serpapi.com/search.json"


@dataclass(frozen=True)
class LiveCheck:
    confirmed: bool
    live_price: int | None
    price_level: str | None
    typical_range: tuple[int, int] | None
    google_url: str | None
    note: str
    error_kind: str | None = None   # "account" (key/quota problem) | "transient"


def parse_flights(payload: dict, cached_price: int, tol: float) -> LiveCheck:
    if not isinstance(payload, dict) or payload.get("error"):
        err = str(payload.get("error") if isinstance(payload, dict) else "bad response")
        if "hasn't returned any results" in err:
            return LiveCheck(False, None, None, None, None, "no flights found on Google Flights")
        kind = "transient" if err.startswith("HTTP 5") else "account"
        return LiveCheck(False, None, None, None, None, f"Google Flights error: {err}", kind)

    url = (payload.get("search_metadata") or {}).get("google_flights_url")
    insights = payload.get("price_insights") or {}
    prices = [f.get("price") for key in ("best_flights", "other_flights")
              for f in payload.get(key) or [] if isinstance(f.get("price"), (int, float))]
    if isinstance(insights.get("lowest_price"), (int, float)):
        prices.append(insights["lowest_price"])
    live = int(min(prices)) if prices else None
    level = insights.get("price_level")
    rng = insights.get("typical_price_range")
    typical = (int(rng[0]), int(rng[1])) if isinstance(rng, list) and len(rng) == 2 else None

    if live is None:
        return LiveCheck(False, None, level, typical, url, "no flights found on Google Flights")
    if live > cached_price * (1 + tol):
        return LiveCheck(False, live, level, typical, url, "cheap price no longer available")
    if level == "low" or (typical and live < typical[0]):
        return LiveCheck(True, live, level, typical, url, "confirmed low by Google Flights")
    return LiveCheck(False, live, level, typical, url,
                     f"Google rates this price '{level or 'unknown'}', not low")


def confirm(fare: Fare, cfg: Config, api_key: str, http_get: HttpGet) -> LiveCheck:
    params = {
        "engine": "google_flights", "type": "1",
        "departure_id": fare.origin_airport, "arrival_id": fare.dest_airport,
        "outbound_date": fare.depart_date.isoformat(), "return_date": fare.return_date.isoformat(),
        "currency": cfg.currency, "hl": "en", "api_key": api_key,
    }
    try:
        payload = http_get(URL, params)
    except Exception as e:
        return LiveCheck(False, None, None, None, None, f"Google Flights unreachable: {e}",
                         "transient")
    return parse_flights(payload, fare.price, cfg.live_tolerance)
