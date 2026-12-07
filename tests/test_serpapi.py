from datetime import date
from pathlib import Path

from tracker.config import load_config
from tracker.models import Fare
from tracker.serpapi import confirm, parse_flights

ROOT = Path(__file__).resolve().parents[1]
FARE = Fare("SIN", "OSA", "SIN", "KIX", date(2027, 7, 1), date(2027, 7, 10), 1000, "TR", 0, "x")


def payload(price=980, level="low", rng=(1200, 1800), insights=True):
    p = {
        "search_metadata": {"status": "Success",
                            "google_flights_url": "https://www.google.com/travel/flights?x"},
        "best_flights": [{"price": price + 50, "flights": []}],
        "other_flights": [{"price": price, "flights": []}],
    }
    if insights:
        p["price_insights"] = {"lowest_price": price, "price_level": level,
                               "typical_price_range": list(rng)}
    return p


def test_low_level_confirms():
    c = parse_flights(payload(), cached_price=1000, tol=0.10)
    assert c.confirmed and c.live_price == 980 and c.price_level == "low"
    assert c.typical_range == (1200, 1800)
    assert c.google_url == "https://www.google.com/travel/flights?x"


def test_typical_level_rejected():
    assert not parse_flights(payload(level="typical", rng=(900, 1300)), 1000, 0.10).confirmed


def test_below_typical_range_confirms_even_if_level_not_low():
    assert parse_flights(payload(level="typical", rng=(1100, 1500)), 1000, 0.10).confirmed


def test_live_price_too_far_above_cached_rejected():
    c = parse_flights(payload(price=1150), 1000, 0.10)
    assert not c.confirmed and "no longer" in c.note


def test_error_or_missing_insights_not_confirmed():
    c = parse_flights({"error": "Invalid API key."}, 1000, 0.10)
    assert not c.confirmed and "Invalid API key" in c.note
    c = parse_flights(payload(insights=False), 1000, 0.10)
    assert not c.confirmed and c.live_price == 980
    c = parse_flights({"search_metadata": {}}, 1000, 0.10)
    assert not c.confirmed and c.live_price is None


def test_confirm_builds_request():
    seen = {}

    def http_get(url, params):
        seen.update(params, url=url)
        return payload()

    cfg = load_config(ROOT / "config.toml")
    assert confirm(FARE, cfg, "key", http_get).confirmed
    assert seen["url"] == "https://serpapi.com/search.json"
    assert seen["engine"] == "google_flights" and seen["type"] == "1"
    assert seen["departure_id"] == "SIN" and seen["arrival_id"] == "KIX"
    assert seen["outbound_date"] == "2027-07-01" and seen["return_date"] == "2027-07-10"
    assert seen["currency"] == "MYR" and seen["api_key"] == "key"


def test_confirm_network_error_not_confirmed():
    def boom(url, params):
        raise OSError("timeout")
    cfg = load_config(ROOT / "config.toml")
    c = confirm(FARE, cfg, "key", boom)
    assert not c.confirmed and "timeout" in c.note
