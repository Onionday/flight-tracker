from datetime import date
from pathlib import Path

from tracker.config import load_config
from tracker.travelpayouts import fetch_fares, parse_prices, scan

ROOT = Path(__file__).resolve().parents[1]


def item(dep, ret, price, dest_airport="NRT", dest="TYO", origin="KUL"):
    return {
        "origin": origin, "destination": dest,
        "origin_airport": origin, "destination_airport": dest_airport,
        "price": price, "airline": "MH", "flight_number": "88",
        "departure_at": f"{dep}T23:30:00+08:00",
        "return_at": f"{ret}T10:00:00+09:00",
        "transfers": 0, "return_transfers": 1,
        "link": "/search/KUL1005NRT20051?t=abc",
    }


def test_parse_prices_reads_fields():
    fares = parse_prices({"success": True, "data": [item("2027-05-10", "2027-05-20", 1450)]},
                         origin="KUL", city="TYO")
    assert len(fares) == 1
    f = fares[0]
    assert f.origin_airport == "KUL" and f.dest_airport == "NRT" and f.city == "TYO"
    assert f.depart_date == date(2027, 5, 10) and f.return_date == date(2027, 5, 20)
    assert f.price == 1450 and f.stay_days == 10 and f.transfers == 1
    assert f.depart_month == "2027-05"
    assert f.route_key == "KUL-TYO-2027-05"
    assert f.link == "https://www.aviasales.com/search/KUL1005NRT20051?t=abc"


def test_parse_prices_failure_or_garbage_is_empty():
    assert parse_prices({"success": False, "error": "unauthorized"}, origin="KUL", city="TYO") == []
    assert parse_prices({"success": True, "data": [{"price": "x"}]}, origin="KUL", city="TYO") == []


def test_fetch_fares_builds_request():
    seen = {}

    def http_get(url, params):
        seen.update(params, url=url)
        return {"success": True, "data": []}

    fetch_fares("SIN", "OSA", "2027-06", "2027-07", "tok", "myr", http_get)
    assert seen["url"].endswith("/aviasales/v3/prices_for_dates")
    assert seen["origin"] == "SIN" and seen["destination"] == "OSA"
    assert seen["departure_at"] == "2027-06" and seen["return_at"] == "2027-07"
    assert seen["one_way"] == "false" and seen["token"] == "tok" and seen["currency"] == "myr"


def test_scan_filters_stay_and_range_and_survives_errors():
    cfg = load_config(ROOT / "config.toml")
    calls = []

    def http_get(url, params):
        calls.append(params)
        if params["destination"] == "OSA":
            raise OSError("network down")
        if params["origin"] == "KUL" and params["destination"] == "TYO":
            return {"success": True, "data": [
                item("2027-05-01", "2027-05-07", 900),    # 6 days -> out
                item("2027-05-01", "2027-05-08", 1000),   # 7 days -> in
                item("2027-05-01", "2027-05-15", 1100),   # 14 days -> in
                item("2027-05-01", "2027-05-16", 800),    # 15 days -> out
                item("2027-04-30", "2027-05-10", 700),    # departs before range -> out
                item("2027-08-31", "2027-09-10", 1200),   # Sept return -> in
            ]}
        return {"success": True, "data": []}

    fares = scan(cfg, "tok", http_get)
    prices = sorted(f.price for f in fares)
    assert prices == [1000, 1100, 1200]  # deduped although returned for several month queries
    # 2 origins x 9 cities x 4 departure months x 2 return months
    assert len(calls) == 144
    assert {c["destination"] for c in calls} >= {"SEL", "PUS", "TPE"}
    assert any(c["departure_at"] == "2027-08" and c["return_at"] == "2027-09" for c in calls)
