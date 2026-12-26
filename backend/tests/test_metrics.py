from datetime import date

import pytest

from app.metrics import (
    bond_price,
    interpolate_yield,
    months_between,
    price_change_pct,
    residual_tenor_months,
    shift_months,
    spread_bps,
    yield_change_bps,
)


def test_bond_price_at_par_when_coupon_equals_yield():
    assert bond_price(3.0, 3.0, 10.0) == pytest.approx(100.0, abs=0.02)


def test_bond_price_falls_when_yield_rises():
    low = bond_price(2.0, 3.0, 10.0)
    high = bond_price(4.0, 3.0, 10.0)
    assert low > high


def test_interpolation():
    points = [(12, 2.0), (120, 3.0), (360, 4.0)]
    assert interpolate_yield(points, 12) == 2.0
    assert interpolate_yield(points, 120) == 3.0
    assert interpolate_yield(points, 66) == pytest.approx(2.5)
    assert interpolate_yield(points, 5) == 2.0
    assert interpolate_yield(points, 400) == 4.0
    assert interpolate_yield([], 120) is None


def test_changes_and_spreads():
    assert yield_change_bps(3.25, 3.0) == 25.0
    assert price_change_pct(101.0, 100.0) == 1.0
    assert spread_bps(4.0, 2.5) == 150.0
    assert yield_change_bps(None, 3.0) is None


def test_dates():
    assert shift_months(date(2026, 11, 27), 12) == date(2025, 11, 27)
    assert months_between(date(2025, 11, 27), date(2026, 11, 27)) == 12
    assert residual_tenor_months(date(2029, 11, 27), date(2026, 11, 27)) == 36
