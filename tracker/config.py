from __future__ import annotations

import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path


@dataclass(frozen=True)
class Config:
    origins: list[str]
    destinations: list[str]
    depart_from: date
    depart_to: date
    min_stay: int = 7
    max_stay: int = 14
    currency: str = "MYR"
    drop_pct: float = 0.20
    min_history_days: int = 7
    window_days: int = 30
    lowest_min_history: int = 3
    lowest_margin: float = 0.05
    realert_drop: float = 0.03
    live_tolerance: float = 0.10
    serp_month_cap: int = 200
    serp_day_cap: int = 5

    def depart_months(self) -> list[str]:
        months, y, m = [], self.depart_from.year, self.depart_from.month
        while (y, m) <= (self.depart_to.year, self.depart_to.month):
            months.append(f"{y:04d}-{m:02d}")
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        return months


def next_month(month: str) -> str:
    y, m = map(int, month.split("-"))
    return f"{y + 1:04d}-01" if m == 12 else f"{y:04d}-{m + 1:02d}"


def load_config(path: str | Path) -> Config:
    raw = tomllib.loads(Path(path).read_text())
    alerts, gf = raw.get("alerts", {}), raw.get("google_flights", {})
    return Config(
        origins=[o.upper() for o in raw["origins"]],
        destinations=[d.upper() for d in raw["destinations"]],
        depart_from=raw["depart_from"],
        depart_to=raw["depart_to"],
        min_stay=raw.get("min_stay", 7),
        max_stay=raw.get("max_stay", 14),
        currency=raw.get("currency", "MYR").upper(),
        drop_pct=alerts.get("drop_pct", 0.20),
        min_history_days=alerts.get("min_history_days", 7),
        window_days=alerts.get("window_days", 30),
        lowest_min_history=alerts.get("lowest_min_history", 3),
        lowest_margin=alerts.get("lowest_margin", 0.05),
        realert_drop=alerts.get("realert_drop", 0.03),
        live_tolerance=gf.get("live_tolerance", 0.10),
        serp_month_cap=gf.get("month_cap", 200),
        serp_day_cap=gf.get("day_cap", 5),
    )
