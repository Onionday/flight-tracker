from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date


@dataclass(frozen=True)
class Fare:
    origin: str          # searched origin code (KUL / SIN)
    city: str            # searched destination city code (TYO, SEL, TPE, ...)
    origin_airport: str
    dest_airport: str
    depart_date: date
    return_date: date
    price: int
    airline: str
    transfers: int       # max stops on either leg
    link: str

    @property
    def stay_days(self) -> int:
        return (self.return_date - self.depart_date).days

    @property
    def depart_month(self) -> str:
        return self.depart_date.strftime("%Y-%m")

    @property
    def route_key(self) -> str:
        return f"{self.origin}-{self.city}-{self.depart_month}"

    @property
    def trip_key(self) -> str:
        return (f"{self.origin_airport}-{self.dest_airport}-"
                f"{self.depart_date.isoformat()}-{self.return_date.isoformat()}")

    def to_dict(self) -> dict:
        d = asdict(self)
        d["depart_date"] = self.depart_date.isoformat()
        d["return_date"] = self.return_date.isoformat()
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Fare":
        d = dict(d)
        d["depart_date"] = date.fromisoformat(d["depart_date"])
        d["return_date"] = date.fromisoformat(d["return_date"])
        return cls(**d)
