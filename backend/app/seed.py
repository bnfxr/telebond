"""Deterministic demo dataset.

The numbers are synthetic. They exist for offline development and testing
without external network calls. The generator produces a
plausible euro-area curve with country spreads and a slow cycle over time.
"""

from __future__ import annotations

import argparse
import math
import random
from datetime import date, timedelta

from dateutil.relativedelta import relativedelta
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .db import SessionLocal, init_db
from .metrics import bond_price, interpolate_yield
from .models import Bond, BondQuote, Country, CurvePoint, IngestionRun
from .timeutils import utcnow

COUNTRIES: dict[str, tuple[str, float]] = {
    "IT": ("Italy", 0.85),
    "DE": ("Germany", 0.00),
    "FR": ("France", 0.35),
    "ES": ("Spain", 0.55),
    "GR": ("Greece", 1.45),
    "BE": ("Belgium", 0.55),
    "AT": ("Austria", 0.45),
    "NL": ("Netherlands", 0.15),
}

TENORS_MONTHS: list[int] = [12, 24, 36, 60, 84, 120, 180, 240, 300, 360]

BASE_CURVE: list[tuple[float, float]] = [
    (1.0, 2.55),
    (2.0, 2.45),
    (3.0, 2.40),
    (5.0, 2.45),
    (7.0, 2.55),
    (10.0, 2.65),
    (15.0, 2.85),
    (20.0, 2.95),
    (25.0, 3.05),
    (30.0, 3.10),
]


def _cycle(d: date) -> tuple[float, float]:
    t = (d - date(2024, 1, 1)).days / 365.25
    level = 0.55 * math.sin(2 * math.pi * t / 2.8) + 0.12 * t
    twist = 0.18 * math.sin(2 * math.pi * t / 3.5)
    return level, twist


def curve_yield(country: str, tenor_years: float, d: date) -> float:
    base = interpolate_yield(BASE_CURVE, tenor_years)
    if base is None:
        base = 2.5
    level, twist = _cycle(d)
    _, spread = COUNTRIES[country]
    spread_cycle = 1.0 + 0.20 * math.sin(2 * math.pi * (d - date(2024, 1, 1)).days / 365.25 / 3.0)
    noise = random.Random(f"{country}:{d.isoformat()}:{tenor_years:.3f}").gauss(0.0, 0.012)
    value = base + level + twist * (tenor_years / 10.0 - 1.0) * 0.30
    value += spread * spread_cycle + noise
    return round(min(12.0, max(0.15, value)), 6)


def _business_days(start: date, end: date) -> list[date]:
    days: list[date] = []
    cursor = start
    while cursor <= end:
        if cursor.weekday() < 5:
            days.append(cursor)
        cursor += timedelta(days=1)
    return days


def _last_business_day(d: date) -> date:
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def seed_demo(
    session: Session,
    today: date | None = None,
    months: int = 13,
    reset: bool = False,
) -> dict[str, int]:
    if reset:
        session.execute(delete(BondQuote))
        session.execute(delete(CurvePoint))
        session.execute(delete(Bond))
        session.execute(delete(IngestionRun))
        session.execute(delete(Country))
        session.commit()

    existing = session.scalar(select(Country.code).limit(1))
    if existing is not None:
        return {
            "countries": session.query(Country).count(),
            "bonds": session.query(Bond).count(),
            "quotes": session.query(BondQuote).count(),
            "curve_points": session.query(CurvePoint).count(),
        }

    end = _last_business_day(today or date.today())
    start = end - relativedelta(months=months)
    days = _business_days(start, end)

    for code, (name, _spread) in COUNTRIES.items():
        session.add(Country(code=code, name=name, currency="EUR"))
    session.flush()

    bonds: list[Bond] = []
    for code, (name, _spread) in COUNTRIES.items():
        for tenor in TENORS_MONTHS:
            tenor_years = tenor / 12.0
            maturity = end + relativedelta(months=tenor)
            coupon = round(curve_yield(code, tenor_years, end), 3)
            bonds.append(
                Bond(
                    isin=f"DEMO{code}{tenor:03d}M",
                    country_code=code,
                    name=f"{name} {tenor // 12}Y benchmark",
                    coupon=coupon,
                    maturity_date=maturity,
                    is_benchmark=True,
                )
            )
    session.add_all(bonds)
    session.flush()

    quote_rows: list[dict] = []
    curve_rows: list[dict] = []
    for bond in bonds:
        for d in days:
            residual_years = max(0.0, (bond.maturity_date - d).days / 365.25)
            ytm = curve_yield(bond.country_code, residual_years, d)
            price = round(bond_price(ytm, bond.coupon, residual_years), 4)
            quote_rows.append(
                {
                    "bond_id": bond.id,
                    "quote_date": d,
                    "clean_price": price,
                    "dirty_price": price,
                    "ytm": ytm,
                    "source": "fixtures",
                }
            )

    for code in COUNTRIES:
        for d in days:
            for tenor in TENORS_MONTHS:
                curve_rows.append(
                    {
                        "country_code": code,
                        "curve_date": d,
                        "tenor_months": tenor,
                        "ytm": curve_yield(code, tenor / 12.0, d),
                        "source": "fixtures",
                    }
                )

    session.bulk_insert_mappings(BondQuote, quote_rows)
    session.bulk_insert_mappings(CurvePoint, curve_rows)
    session.add(
        IngestionRun(
            source="fixtures",
            started_at=utcnow(),
            finished_at=utcnow(),
            status="ok",
            rows=len(quote_rows) + len(curve_rows),
        )
    )
    session.commit()

    return {
        "countries": len(COUNTRIES),
        "bonds": len(bonds),
        "quotes": len(quote_rows),
        "curve_points": len(curve_rows),
        "days": len(days),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed TeleBond demo data")
    parser.add_argument("--reset", action="store_true", help="delete existing data first")
    parser.add_argument("--months", type=int, default=13, help="history depth in months")
    args = parser.parse_args()

    init_db()
    with SessionLocal() as session:
        stats = seed_demo(session, months=args.months, reset=args.reset)
    print("seed complete:", stats)


if __name__ == "__main__":
    main()
