from __future__ import annotations

import math
from collections.abc import Iterable
from datetime import date

from dateutil.relativedelta import relativedelta

PERIODS: dict[str, int] = {"1m": 1, "3m": 3, "6m": 6, "12m": 12}


def bond_price(ytm: float, coupon: float, years: float, freq: int = 1) -> float:
    """Approximate clean price (% of par) for an annual-coupon bond.

    ``ytm`` and ``coupon`` are percentages (3.0 means 3.00%).
    """
    if years <= 0:
        return 100.0
    periods = max(1, int(round(years * freq)))
    coupon_payment = coupon / freq
    period_yield = (ytm / 100.0) / freq
    if period_yield <= -0.999:
        return 0.0
    discount = 1.0 + period_yield
    pv_coupons = sum(coupon_payment / (discount**k) for k in range(1, periods + 1))
    pv_par = 100.0 / (discount**periods)
    return pv_coupons + pv_par


def yield_change_bps(current: float | None, previous: float | None) -> float | None:
    if current is None or previous is None:
        return None
    return round((current - previous) * 100.0, 2)


def price_change_pct(current: float | None, previous: float | None) -> float | None:
    if current is None or previous is None or previous == 0:
        return None
    return round((current / previous - 1.0) * 100.0, 3)


def spread_bps(country_yield: float | None, base_yield: float | None) -> float | None:
    if country_yield is None or base_yield is None:
        return None
    return round((country_yield - base_yield) * 100.0, 2)


def months_between(start: date, end: date) -> int:
    """Whole months between two dates, rounded to nearest month."""
    months = (end.year - start.year) * 12 + (end.month - start.month)
    if end.day < start.day:
        months -= 1
    return max(0, months)


def residual_tenor_months(maturity: date, as_of: date) -> int:
    return max(0, months_between(as_of, maturity))


def shift_months(d: date, months: int) -> date:
    return d - relativedelta(months=months)


def interpolate_yield(points: Iterable[tuple[float, float]], tenor: float) -> float | None:
    """Linear interpolation over (tenor_months, ytm) points.

    Flat extrapolation outside the observed range keeps curves usable when a
    bond sits just beyond the last benchmark point.
    """
    ordered = sorted(points)
    if not ordered:
        return None
    if tenor <= ordered[0][0]:
        return ordered[0][1]
    if tenor >= ordered[-1][0]:
        return ordered[-1][1]
    for (x0, y0), (x1, y1) in zip(ordered, ordered[1:], strict=False):
        if x0 <= tenor <= x1:
            if math.isclose(x1, x0):
                return y1
            weight = (tenor - x0) / (x1 - x0)
            return y0 + weight * (y1 - y0)
    return ordered[-1][1]


def annualized_return(price_start: float, price_end: float, years: float) -> float | None:
    if price_start <= 0 or years <= 0:
        return None
    return (price_end / price_start) ** (1.0 / years) - 1.0
