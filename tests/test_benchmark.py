from datetime import date, timedelta
from pathlib import Path

import pytest

from tracker.benchmark import find_candidates, is_new_deal
from tracker.config import load_config
from tracker.db import open_db, record_alert, save_daily_best
from tracker.models import Fare

ROOT = Path(__file__).resolve().parents[1]
TODAY = date(2027, 1, 20)


@pytest.fixture
def cfg():
    return load_config(ROOT / "config.toml")


@pytest.fixture
def conn(tmp_path):
    return open_db(tmp_path / "t.db")


def fare(price, dep=date(2027, 6, 10)):
    return Fare("KUL", "TYO", "KUL", "NRT", dep, dep + timedelta(days=9), price, "MH", 0, "x")


def seed(conn, prices):
    """prices[0] is the oldest day; the last one is yesterday."""
    for i, p in enumerate(prices):
        save_daily_best(conn, TODAY - timedelta(days=len(prices) - i), [fare(p)])


def test_daily_best_keeps_cheapest_per_route(conn, cfg):
    save_daily_best(conn, TODAY, [fare(1500), fare(1200, date(2027, 6, 3)), fare(1300)])
    (c,) = conn.execute("SELECT price FROM daily_best").fetchall()
    assert c[0] == 1200


def test_no_candidates_without_history(conn, cfg):
    save_daily_best(conn, TODAY, [fare(100)])
    assert find_candidates(conn, cfg, TODAY) == []


def test_below_usual_needs_7_days(conn, cfg):
    seed(conn, [1000] * 6)
    save_daily_best(conn, TODAY, [fare(700)])
    cands = find_candidates(conn, cfg, TODAY)
    # 6 days: below_usual not allowed, but lowest_ever (>=3 days) is
    assert [c.reason for c in cands] == ["lowest_ever"]


def test_below_usual_boundary(conn, cfg):
    seed(conn, [1000] * 7 + [600])  # yesterday was a dip -> today's 800 isn't lowest ever
    save_daily_best(conn, TODAY, [fare(800)])
    (c,) = find_candidates(conn, cfg, TODAY)
    assert c.reason == "below_usual" and c.benchmark == 1000 and c.pct_below == pytest.approx(0.20)


def test_not_far_enough_below(conn, cfg):
    seed(conn, [1000] * 7 + [600])
    save_daily_best(conn, TODAY, [fare(801)])
    assert find_candidates(conn, cfg, TODAY) == []


def test_window_ignores_old_days(conn, cfg):
    seed(conn, [5000] * 20 + [1000] * 30)  # old expensive days are outside the 30-day window
    save_daily_best(conn, TODAY, [fare(950)])
    (c,) = find_candidates(conn, cfg, TODAY)
    assert c.reason == "lowest_ever" and c.benchmark == 1000


def test_lowest_ever_needs_3_days(conn, cfg):
    seed(conn, [1000] * 2)
    save_daily_best(conn, TODAY, [fare(900)])
    assert find_candidates(conn, cfg, TODAY) == []


def test_dedupe(conn, cfg):
    f = fare(800)
    assert is_new_deal(conn, cfg, f)
    record_alert(conn, f, TODAY, confirmed=True)
    assert not is_new_deal(conn, cfg, f)
    assert not is_new_deal(conn, cfg, fare(780))   # only 2.5% cheaper
    assert is_new_deal(conn, cfg, fare(776))       # 3% cheaper


def test_lowest_ever_needs_margin(conn, cfg):
    seed(conn, [1000] * 3)
    save_daily_best(conn, TODAY, [fare(990)])   # only 1% below previous minimum
    assert find_candidates(conn, cfg, TODAY) == []
    save_daily_best(conn, TODAY, [fare(950)])   # 5% below
    assert [c.reason for c in find_candidates(conn, cfg, TODAY)] == ["lowest_ever"]
