"""Unified official institutional ingestion orchestrator.

Combines official central bank yield curves into a single `official` dataset:
- Germany (DE): Deutsche Bundesbank BBSIS (daily, 6M–30Y, from 1997)
- France (FR): Banque de France Webstat OAT TEC (daily, 1Y–30Y, from 2004)
- Spain (ES): Banco de España ti_1_3.csv (daily, 6M–15Y, from 1987) +
  be2207.csv (monthly 30Y, from 2019)
- Italy (IT): Banca d'Italia BMK0200 (daily 3Y/5Y/10Y/30Y, from 1988) +
  BOT0100 (fortnightly 6M/1Y, from 1984)
- All 8 countries: ECB Data Portal IRS (monthly 10Y baseline & cross-check, from 2001)

Stores raw observations in `curve_points` (`source="official"`) and synthesizes
official benchmark `bonds` + `bond_quotes` (`source="official"`) so the Ladder,
Bond Detail, Search, Compare, and CSV Export views all work seamlessly on real
institutional data.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta

from dateutil.relativedelta import relativedelta
from sqlalchemy import func, insert, select, update
from sqlalchemy.orm import Session

from ..metrics import bond_price
from ..models import Bond, BondQuote, Country, CurvePoint, IngestionRun
from ..timeutils import utcnow
from .bancaditalia import BancaDItaliaAdapter
from .banquedefrance import BanqueDeFranceAdapter
from .base import CurveObservation
from .bde import BdeAdapter
from .bundesbank import BundesbankAdapter
from .ecb import EcbAdapter

logger = logging.getLogger("telebond.official")

SOURCE_NAME = "official"
_BULK_CHUNK = 5000

COUNTRY_NAMES: dict[str, str] = {
    "IT": "Italy",
    "DE": "Germany",
    "FR": "France",
    "ES": "Spain",
    "GR": "Greece",
    "BE": "Belgium",
    "AT": "Austria",
    "NL": "Netherlands",
}


def _ensure_countries(db: Session) -> None:
    existing = set(db.scalars(select(Country.code)).all())
    added = False
    for code, name in COUNTRY_NAMES.items():
        if code not in existing:
            db.add(Country(code=code, name=name, currency="EUR"))
            added = True
    if added:
        db.commit()


def _tenor_label(tenor_months: int) -> str:
    if tenor_months % 12 == 0:
        return f"{tenor_months // 12}Y"
    return f"{tenor_months}M"


def _collect_observations(
    start: date, end: date
) -> tuple[dict[tuple[str, date, int], float], dict[tuple[str, int], str], list[str]]:
    """Fetch from all institutional adapters; national sources override ECB on overlap."""
    merged: dict[tuple[str, date, int], float] = {}
    providers: dict[tuple[str, int], str] = {}
    warnings: list[str] = []

    adapters: list[tuple[str, object]] = [
        ("ECB", EcbAdapter()),
        ("Bundesbank", BundesbankAdapter()),
        ("Banco de España", BdeAdapter()),
        ("Banca d'Italia", BancaDItaliaAdapter()),
        ("Banque de France", BanqueDeFranceAdapter()),
    ]

    for label, adapter in adapters:
        try:
            obs_list: list[CurveObservation] = adapter.fetch_curve(start, end)
        except Exception as exc:  # noqa: BLE001 - continue with remaining institutions
            msg = f"{label}: {exc}"
            logger.warning("official adapter failed: %s", msg)
            warnings.append(msg)
            continue

        for obs in obs_list:
            key = (obs.country_code, obs.curve_date, obs.tenor_months)
            merged[key] = obs.ytm
            providers[(obs.country_code, obs.tenor_months)] = label

    return merged, providers, warnings


def _bulk_insert(db: Session, model: type, rows: list[dict]) -> None:
    for idx in range(0, len(rows), _BULK_CHUNK):
        db.execute(insert(model), rows[idx : idx + _BULK_CHUNK])


def ingest_official(
    db: Session,
    months: int = 15,
    start_date: date | None = None,
) -> dict[str, int | list[str]]:
    end = date.today()
    start = (
        start_date
        if start_date is not None
        else end - timedelta(days=months * 31)
    )
    merged, providers, warnings = _collect_observations(start, end)
    if not merged:
        detail = "; ".join(warnings) if warnings else "no observations returned"
        raise RuntimeError(f"Official ingestion returned no data ({detail})")

    _ensure_countries(db)

    merged_dates = [cd for _, cd, _ in merged]
    sync_start = min(start, min(merged_dates))
    sync_end = max(end, max(merged_dates))

    # 1. Upsert curve_points for source="official" in [sync_start, sync_end]
    existing_curves: dict[tuple[str, date, int], tuple[int, float]] = {
        (cc, cd, tm): (row_id, ytm)
        for row_id, cc, cd, tm, ytm in db.execute(
            select(
                CurvePoint.id,
                CurvePoint.country_code,
                CurvePoint.curve_date,
                CurvePoint.tenor_months,
                CurvePoint.ytm,
            ).where(
                CurvePoint.source == SOURCE_NAME,
                CurvePoint.curve_date >= sync_start,
                CurvePoint.curve_date <= sync_end,
            )
        ).all()
    }
    new_curve_rows: list[dict] = []
    curve_updates: list[tuple[int, float]] = []
    for (country_code, curve_date, tenor_months), ytm in merged.items():
        existing = existing_curves.get((country_code, curve_date, tenor_months))
        if existing is None:
            new_curve_rows.append(
                {
                    "country_code": country_code,
                    "curve_date": curve_date,
                    "tenor_months": tenor_months,
                    "ytm": ytm,
                    "source": SOURCE_NAME,
                }
            )
        elif abs(existing[1] - ytm) > 1e-6:
            curve_updates.append((existing[0], ytm))

    if new_curve_rows:
        _bulk_insert(db, CurvePoint, new_curve_rows)
    for row_id, ytm in curve_updates:
        db.execute(update(CurvePoint).where(CurvePoint.id == row_id).values(ytm=ytm))
    curves_written = len(new_curve_rows) + len(curve_updates)
    db.flush()

    # 2. Sync official benchmark bonds from latest observed point per (country, tenor)
    latest_subq = (
        select(
            CurvePoint.country_code.label("country_code"),
            CurvePoint.tenor_months.label("tenor_months"),
            func.max(CurvePoint.curve_date).label("max_date"),
        )
        .where(CurvePoint.source == SOURCE_NAME)
        .group_by(CurvePoint.country_code, CurvePoint.tenor_months)
        .subquery()
    )
    latest_rows = db.execute(
        select(
            CurvePoint.country_code,
            CurvePoint.tenor_months,
            CurvePoint.curve_date,
            CurvePoint.ytm,
        )
        .join(
            latest_subq,
            (CurvePoint.country_code == latest_subq.c.country_code)
            & (CurvePoint.tenor_months == latest_subq.c.tenor_months)
            & (CurvePoint.curve_date == latest_subq.c.max_date),
        )
        .where(CurvePoint.source == SOURCE_NAME)
    ).all()

    if not latest_rows:
        db.commit()
        return {"curve_points": curves_written, "bonds": 0, "quotes": 0, "warnings": warnings}

    global_latest = max(row[2] for row in latest_rows)
    existing_bonds: dict[str, Bond] = {
        bond.isin: bond
        for bond in db.scalars(select(Bond).where(Bond.isin.like("OFF%"))).all()
    }

    bonds_synced: dict[tuple[str, int], Bond] = {}
    for country_code, tenor_months, _latest_date, latest_ytm in sorted(latest_rows):
        isin = f"OFF{country_code}{tenor_months:03d}M"
        provider = providers.get((country_code, tenor_months))
        country_name = COUNTRY_NAMES.get(country_code, country_code)
        maturity_date = global_latest + relativedelta(months=tenor_months)
        coupon = round(latest_ytm, 3)

        bond = existing_bonds.get(isin)
        if bond is None:
            name = f"{country_name} {_tenor_label(tenor_months)} ({provider or 'Official'})"
            bond = Bond(
                isin=isin,
                country_code=country_code,
                name=name,
                coupon=coupon,
                maturity_date=maturity_date,
                is_benchmark=True,
            )
            db.add(bond)
            existing_bonds[isin] = bond
        else:
            if provider is not None:
                bond.name = f"{country_name} {_tenor_label(tenor_months)} ({provider})"
            bond.maturity_date = maturity_date
            bond.coupon = coupon
        bonds_synced[(country_code, tenor_months)] = bond
    db.flush()

    # 3. Sync bond_quotes for [sync_start, sync_end] using constant-maturity pricing
    bond_ids = [b.id for b in bonds_synced.values()]
    existing_quotes: dict[tuple[int, date], tuple[int, float, float]] = {
        (bond_id, quote_date): (row_id, ytm, clean_price)
        for row_id, bond_id, quote_date, ytm, clean_price in db.execute(
            select(
                BondQuote.id,
                BondQuote.bond_id,
                BondQuote.quote_date,
                BondQuote.ytm,
                BondQuote.clean_price,
            ).where(
                BondQuote.bond_id.in_(bond_ids),
                BondQuote.quote_date >= sync_start,
                BondQuote.quote_date <= sync_end,
            )
        ).all()
    }

    window_points = db.execute(
        select(
            CurvePoint.country_code,
            CurvePoint.tenor_months,
            CurvePoint.curve_date,
            CurvePoint.ytm,
        ).where(
            CurvePoint.source == SOURCE_NAME,
            CurvePoint.curve_date >= sync_start,
            CurvePoint.curve_date <= sync_end,
        )
    ).all()

    new_quote_rows: list[dict] = []
    quote_updates: list[tuple[int, float, float]] = []
    for country_code, tenor_months, curve_date, ytm in window_points:
        bond = bonds_synced.get((country_code, tenor_months))
        if bond is None:
            continue
        residual_years = tenor_months / 12.0
        price = round(bond_price(ytm, bond.coupon, residual_years), 4)
        existing_q = existing_quotes.get((bond.id, curve_date))
        if existing_q is None:
            new_quote_rows.append(
                {
                    "bond_id": bond.id,
                    "quote_date": curve_date,
                    "clean_price": price,
                    "dirty_price": price,
                    "ytm": ytm,
                    "source": SOURCE_NAME,
                }
            )
        elif abs(existing_q[1] - ytm) > 1e-6 or abs(existing_q[2] - price) > 1e-4:
            quote_updates.append((existing_q[0], ytm, price))

    if new_quote_rows:
        _bulk_insert(db, BondQuote, new_quote_rows)
    for row_id, ytm, price in quote_updates:
        db.execute(
            update(BondQuote)
            .where(BondQuote.id == row_id)
            .values(ytm=ytm, clean_price=price, dirty_price=price)
        )
    quotes_written = len(new_quote_rows) + len(quote_updates)

    db.commit()
    return {
        "curve_points": curves_written,
        "bonds": len(bonds_synced),
        "quotes": quotes_written,
        "warnings": warnings,
    }


def run(
    db: Session,
    months: int = 15,
    start_date: date | None = None,
) -> int:
    run_row = IngestionRun(source=SOURCE_NAME, started_at=utcnow())
    db.add(run_row)
    db.commit()
    try:
        stats = ingest_official(db, months=months, start_date=start_date)
        total_rows = int(stats["curve_points"]) + int(stats["quotes"])
        warnings = stats["warnings"]
        run_row.status = "ok"
        run_row.rows = total_rows
        if isinstance(warnings, list) and warnings:
            run_row.error = "partial warnings: " + "; ".join(warnings)
        run_row.finished_at = utcnow()
        db.commit()
        return total_rows
    except Exception as exc:
        run_row.status = "error"
        run_row.error = str(exc)
        run_row.finished_at = utcnow()
        db.commit()
        raise
