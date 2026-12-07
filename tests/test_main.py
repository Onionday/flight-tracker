from datetime import date, timedelta
from pathlib import Path

import pytest

from tracker.config import load_config
from tracker.main import run

ROOT = Path(__file__).resolve().parents[1]
ENV = {"TRAVELPAYOUTS_TOKEN": "t", "SERPAPI_KEY": "s"}
START = date(2027, 1, 5)  # a Tuesday


class FakeWorld:
    """Fake Travelpayouts + SerpApi. KUL-TYO June has a fare at `price`; nothing else."""

    def __init__(self):
        self.price = 1000
        self.live = None        # live Google price; None -> same as cached
        self.level = "low"
        self.serp_calls = 0
        self.tp_ok = True

    def __call__(self, url, params):
        if "serpapi" in url:
            self.serp_calls += 1
            live = self.live if self.live is not None else self.price
            return {"search_metadata": {"google_flights_url": "https://g/x"},
                    "best_flights": [{"price": live}],
                    "price_insights": {"lowest_price": live, "price_level": self.level,
                                       "typical_price_range": ([live + 300, live + 900] if self.level == "low"
                                                               else [live - 200, live + 400])}}
        if not self.tp_ok:
            return {"success": False, "error": "server error"}
        if (params["origin"], params["destination"], params["departure_at"]) == ("KUL", "TYO", "2027-06"):
            return {"success": True, "data": [{
                "origin_airport": "KUL", "destination_airport": "NRT", "price": self.price,
                "airline": "MH", "departure_at": "2027-06-10T23:30:00+08:00",
                "return_at": "2027-06-19T10:00:00+09:00", "transfers": 0, "return_transfers": 0,
                "link": "/search/abc"}]}
        return {"success": True, "data": []}


@pytest.fixture
def setup(tmp_path):
    cfg = load_config(ROOT / "config.toml")
    world, sent = FakeWorld(), []
    db = tmp_path / "p.db"

    def day(d, env=ENV):
        # weekly digests are tested separately; keep only alert/warning emails here
        return run(cfg, db, d, env, world,
                   lambda s, b: None if "Weekly" in s else sent.append((s, b)))
    return world, sent, day


def test_cold_start_then_drop_alerts_once(setup):
    world, sent, day = setup
    for i in range(8):
        day(START + timedelta(days=i))
    assert sent == [] and world.serp_calls == 0

    world.price = 700
    s = day(START + timedelta(days=8))
    assert s.alerts_sent == 1 and world.serp_calls == 1
    subject, body = sent[-1]
    assert "Flight deal" in subject and "MYR 700" in subject
    assert "Tokyo" in body and "30% below" in body and "https://g/x" in body
    assert "https://www.aviasales.com/search/abc" in body

    day(START + timedelta(days=9))          # same fare again -> no email, no search
    assert len(sent) == 1 and world.serp_calls == 1


def test_not_confirmed_by_google_sends_nothing_and_isnt_rechecked(setup):
    world, sent, day = setup
    for i in range(8):
        day(START + timedelta(days=i))
    world.price, world.level, world.live = 700, "typical", 700
    day(START + timedelta(days=8))
    assert sent == [] and world.serp_calls == 1
    day(START + timedelta(days=9))
    assert world.serp_calls == 1  # same trip, same price -> don't spend another search


def test_month_cap_sends_unconfirmed(setup):
    world, sent, day = setup
    for i in range(8):
        day(START + timedelta(days=i))
    world.price = 700
    s = day(START + timedelta(days=8), env={"TRAVELPAYOUTS_TOKEN": "t"})  # no SerpApi key
    assert s.alerts_sent == 1 and world.serp_calls == 0
    assert "unconfirmed" in sent[-1][0].lower()


def test_three_empty_runs_warn(setup):
    world, sent, day = setup
    world.tp_ok = False
    for i in range(3):
        day(START + timedelta(days=i))
    assert len(sent) == 1 and "not getting prices" in sent[0][0].lower()


def test_monday_digest(tmp_path):
    cfg, sent = load_config(ROOT / "config.toml"), []
    run(cfg, tmp_path / "p.db", date(2027, 1, 11), ENV, FakeWorld(),  # a Monday
        lambda s, b: sent.append((s, b)))
    assert len(sent) == 1 and "weekly" in sent[0][0].lower()
    assert "MYR 1,000" in sent[0][1]
