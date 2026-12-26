from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date


@dataclass(slots=True)
class CurveObservation:
    country_code: str
    curve_date: date
    tenor_months: int
    ytm: float


@dataclass(slots=True)
class BondObservation:
    isin: str
    country_code: str
    name: str
    coupon: float
    maturity_date: date
    quote_date: date
    clean_price: float
    ytm: float
    source: str


class SourceAdapter(ABC):
    name: str

    @abstractmethod
    def fetch_curve(self, start: date, end: date) -> list[CurveObservation]:
        """Return fixed-tenor curve observations for the date range."""

    def fetch_bonds(self, start: date, end: date) -> list[BondObservation]:
        """Return actual bond observations. Optional for curve-only sources."""
        return []
