from __future__ import annotations

import re
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..metrics import (
    PERIODS,
    interpolate_yield,
    price_change_pct,
    residual_tenor_months,
    shift_months,
    spread_bps,
    yield_change_bps,
)
from ..models import Bond, BondQuote, Country, CurvePoint, IngestionRun
from ..schemas import (
    BondDetailResponse,
    BondInfo,
    CompareResponse,
    CompareRow,
    CompareSeries,
    CurveEvolutionResponse,
    CurvePointOut,
    CurveResponse,
    CurveSeries,
    CurveShiftRow,
    CurveSnapshot,
    HistoryPoint,
    LadderResponse,
    LadderRow,
    MetaResponse,
    PeriodStat,
    QuotePoint,
    SearchResult,
    SpreadResponse,
    SpreadRow,
)

RANGE_MONTHS: dict[str, int | None] = {
    "1m": 1,
    "3m": 3,
    "6m": 6,
    "1y": 12,
    "2y": 24,
    "5y": 60,
    "10y": 120,
    "20y": 240,
    "all": None,
}

SNAPSHOT_PERIODS: dict[str, int] = {
    "1m": 1,
    "3m": 3,
    "6m": 6,
    "12m": 12,
    "1y": 12,
    "2y": 24,
    "5y": 60,
    "10y": 120,
    "20y": 240,
}

_PERIOD_LABELS: dict[str, str] = {
    "today": "Today",
    "1m": "1M ago",
    "3m": "3M ago",
    "6m": "6M ago",
    "12m": "1Y ago",
    "1y": "1Y ago",
    "2y": "2Y ago",
    "5y": "5Y ago",
    "10y": "10Y ago",
    "20y": "20Y ago",
}

_OFFICIAL_ISIN_RE = re.compile(r"^OFF[A-Z]{2}(\d{3})M$")

COUNTRY_ALIASES: dict[str, str] = {
    "italy": "IT",
    "italia": "IT",
    "germany": "DE",
    "deutschland": "DE",
    "germania": "DE",
    "france": "FR",
    "francia": "FR",
    "spain": "ES",
    "spagna": "ES",
    "greece": "GR",
    "grecia": "GR",
    "belgium": "BE",
    "belgio": "BE",
    "austria": "AT",
    "netherlands": "NL",
    "holland": "NL",
    "paesi bassi": "NL",
    "olanda": "NL",
}


def get_countries(db: Session) -> list[Country]:
    return list(db.scalars(select(Country).order_by(Country.code)).all())


def _active_curve_source(db: Session) -> str | None:
    available = set(db.scalars(select(CurvePoint.source).distinct()).all())
    if not available:
        return None
    preferred = settings.data_source.lower()
    if preferred in available:
        return preferred
    for candidate in ("official", "ecb", "fixtures"):
        if candidate in available:
            return candidate
    return sorted(available)[0]


def _active_quote_source(db: Session) -> str | None:
    available = set(db.scalars(select(BondQuote.source).distinct()).all())
    if not available:
        return None
    preferred = settings.data_source.lower()
    if preferred in available:
        return preferred
    for candidate in ("official", "fixtures"):
        if candidate in available:
            return candidate
    return sorted(available)[0]


def earliest_quote_date(db: Session) -> date | None:
    source = _active_quote_source(db)
    if source is None:
        return None
    return db.scalar(
        select(func.min(BondQuote.quote_date)).where(BondQuote.source == source)
    )


def latest_quote_date(db: Session) -> date | None:
    source = _active_quote_source(db)
    if source is None:
        return None
    return db.scalar(
        select(func.max(BondQuote.quote_date)).where(BondQuote.source == source)
    )


def earliest_curve_date(db: Session) -> date | None:
    source = _active_curve_source(db)
    if source is None:
        return None
    return db.scalar(
        select(func.min(CurvePoint.curve_date)).where(CurvePoint.source == source)
    )


def latest_curve_date(db: Session) -> date | None:
    source = _active_curve_source(db)
    if source is None:
        return None
    return db.scalar(
        select(func.max(CurvePoint.curve_date)).where(CurvePoint.source == source)
    )


def _max_quote_date_before(db: Session, target: date) -> date | None:
    source = _active_quote_source(db)
    if source is None:
        return None
    return db.scalar(
        select(func.max(BondQuote.quote_date)).where(
            BondQuote.source == source,
            BondQuote.quote_date <= target,
        )
    )


def _max_curve_date_before(db: Session, target: date) -> date | None:
    source = _active_curve_source(db)
    if source is None:
        return None
    return db.scalar(
        select(func.max(CurvePoint.curve_date)).where(
            CurvePoint.source == source,
            CurvePoint.curve_date <= target,
        )
    )


def resolve_quote_date(db: Session, expr: str) -> date | None:
    latest = latest_quote_date(db)
    if latest is None:
        return None
    expr = (expr or "today").strip().lower()
    if expr in {"today", "latest", ""}:
        return latest
    if expr in SNAPSHOT_PERIODS:
        return _max_quote_date_before(db, shift_months(latest, SNAPSHOT_PERIODS[expr]))
    try:
        return _max_quote_date_before(db, date.fromisoformat(expr))
    except ValueError:
        return latest


def resolve_curve_date(db: Session, expr: str) -> date | None:
    latest = latest_curve_date(db)
    if latest is None:
        return None
    expr = (expr or "today").strip().lower()
    if expr in {"today", "latest", ""}:
        return latest
    if expr in SNAPSHOT_PERIODS:
        return _max_curve_date_before(db, shift_months(latest, SNAPSHOT_PERIODS[expr]))
    try:
        return _max_curve_date_before(db, date.fromisoformat(expr))
    except ValueError:
        return latest


def quote_at(
    db: Session, bond_id: int, target: date, source: str | None = None
) -> BondQuote | None:
    stmt = select(BondQuote).where(
        BondQuote.bond_id == bond_id,
        BondQuote.quote_date <= target,
    )
    if source is not None:
        stmt = stmt.where(BondQuote.source == source)
    return db.scalars(stmt.order_by(BondQuote.quote_date.desc()).limit(1)).first()


def curve_points_at(
    db: Session,
    country_code: str,
    target: date,
    max_age_days: int = 90,
) -> list[tuple[int, float]]:
    source = _active_curve_source(db)
    if source is None:
        return []
    min_date = target - timedelta(days=max_age_days)
    latest_per_tenor = (
        select(
            CurvePoint.tenor_months.label("tenor_months"),
            func.max(CurvePoint.curve_date).label("max_date"),
        )
        .where(
            CurvePoint.source == source,
            CurvePoint.country_code == country_code,
            CurvePoint.curve_date <= target,
            CurvePoint.curve_date >= min_date,
        )
        .group_by(CurvePoint.tenor_months)
        .subquery()
    )
    rows = db.scalars(
        select(CurvePoint)
        .join(
            latest_per_tenor,
            (CurvePoint.tenor_months == latest_per_tenor.c.tenor_months)
            & (CurvePoint.curve_date == latest_per_tenor.c.max_date),
        )
        .where(
            CurvePoint.source == source,
            CurvePoint.country_code == country_code,
        )
    ).all()
    return sorted((row.tenor_months, row.ytm) for row in rows)


def curve_yield_at(
    db: Session, country_code: str, target: date, tenor_months: int
) -> float | None:
    return interpolate_yield(curve_points_at(db, country_code, target), tenor_months)


def _parse_countries(raw: str | None) -> list[str] | None:
    if not raw:
        return None
    codes = [item.strip().upper() for item in raw.split(",") if item.strip()]
    return codes or None


def _effective_tenor_months(bond: Bond, as_of: date) -> int:
    match = _OFFICIAL_ISIN_RE.match(bond.isin)
    if match:
        return int(match.group(1))
    return residual_tenor_months(bond.maturity_date, as_of)


def get_ladder(
    db: Session,
    date_expr: str = "today",
    countries: str | None = None,
    maturity_min: int = 6,
    maturity_max: int = 600,
) -> LadderResponse:
    as_of = resolve_quote_date(db, date_expr)
    if as_of is None:
        return LadderResponse(as_of=None, count=0, rows=[])

    codes = _parse_countries(countries)
    stmt = (
        select(Bond, Country)
        .join(Country, Bond.country_code == Country.code)
        .where(Bond.maturity_date > as_of)
    )
    if codes:
        stmt = stmt.where(Bond.country_code.in_(codes))
    pairs = db.execute(stmt).all()

    quote_source = _active_quote_source(db)
    de_curve = curve_points_at(db, "DE", as_of)
    rows: list[LadderRow] = []

    for bond, country in pairs:
        quote = quote_at(db, bond.id, as_of, source=quote_source)
        if quote is None:
            continue
        tenor = _effective_tenor_months(bond, as_of)
        if tenor < maturity_min or tenor > maturity_max:
            continue

        changes: dict[str, float | None] = {}
        price_changes: dict[str, float | None] = {}
        for key, months in PERIODS.items():
            previous = quote_at(
                db, bond.id, shift_months(as_of, months), source=quote_source
            )
            changes[key] = yield_change_bps(quote.ytm, previous.ytm if previous else None)
            price_changes[key] = price_change_pct(
                quote.clean_price, previous.clean_price if previous else None
            )

        de_yield = interpolate_yield(de_curve, tenor)
        rows.append(
            LadderRow(
                isin=bond.isin,
                name=bond.name,
                country_code=bond.country_code,
                country_name=country.name,
                coupon=bond.coupon,
                maturity_date=bond.maturity_date,
                tenor_months=tenor,
                price=round(quote.clean_price, 4),
                ytm=round(quote.ytm, 6),
                spread_vs_de_bps=spread_bps(quote.ytm, de_yield),
                change_1m_bps=changes["1m"],
                change_3m_bps=changes["3m"],
                change_6m_bps=changes["6m"],
                change_12m_bps=changes["12m"],
                price_change_1m_pct=price_changes["1m"],
                price_change_3m_pct=price_changes["3m"],
                price_change_6m_pct=price_changes["6m"],
                price_change_12m_pct=price_changes["12m"],
                as_of=quote.quote_date,
            )
        )

    rows.sort(key=lambda row: (row.country_code, row.tenor_months))
    return LadderResponse(as_of=as_of, count=len(rows), rows=rows)


def get_bond_detail(db: Session, isin: str, range_key: str = "1y") -> BondDetailResponse | None:
    row = db.execute(
        select(Bond, Country)
        .join(Country, Bond.country_code == Country.code)
        .where(Bond.isin == isin)
    ).first()
    if row is None:
        return None
    bond, country = row

    as_of = db.scalar(
        select(func.max(BondQuote.quote_date)).where(BondQuote.bond_id == bond.id)
    )
    if as_of is None:
        return None
    current = quote_at(db, bond.id, as_of)
    if current is None:
        return None

    tenor = _effective_tenor_months(bond, as_of)
    de_yield = curve_yield_at(db, "DE", as_of, tenor)

    stats: list[PeriodStat] = [
        PeriodStat(
            period="today",
            date=current.quote_date,
            price=round(current.clean_price, 4),
            ytm=round(current.ytm, 6),
            yield_change_bps=0.0,
            price_change_pct=0.0,
        )
    ]
    for key, months in PERIODS.items():
        previous = quote_at(db, bond.id, shift_months(as_of, months))
        stats.append(
            PeriodStat(
                period=key,
                date=previous.quote_date if previous else None,
                price=round(previous.clean_price, 4) if previous else None,
                ytm=round(previous.ytm, 6) if previous else None,
                yield_change_bps=yield_change_bps(
                    current.ytm, previous.ytm if previous else None
                ),
                price_change_pct=price_change_pct(
                    current.clean_price, previous.clean_price if previous else None
                ),
            )
        )

    months = RANGE_MONTHS.get(range_key, 12)
    history_stmt = select(BondQuote).where(BondQuote.bond_id == bond.id)
    if months is not None:
        history_stmt = history_stmt.where(
            BondQuote.quote_date >= shift_months(as_of, months)
        )
    history_stmt = history_stmt.order_by(BondQuote.quote_date.asc())
    history_rows = db.scalars(history_stmt).all()
    history = [
        QuotePoint(
            date=item.quote_date,
            price=round(item.clean_price, 4),
            ytm=round(item.ytm, 6),
        )
        for item in history_rows
    ]

    return BondDetailResponse(
        bond=BondInfo(
            isin=bond.isin,
            name=bond.name,
            country_code=bond.country_code,
            country_name=country.name,
            coupon=bond.coupon,
            maturity_date=bond.maturity_date,
            tenor_months=tenor,
        ),
        as_of=as_of,
        current_price=round(current.clean_price, 4),
        current_ytm=round(current.ytm, 6),
        spread_vs_de_bps=spread_bps(current.ytm, de_yield),
        stats=stats,
        history=history,
    )


def get_curve(db: Session, countries: str | None, date_expr: str = "today") -> CurveResponse:
    as_of = resolve_curve_date(db, date_expr)
    if as_of is None:
        return CurveResponse(as_of=None, series=[])

    codes = _parse_countries(countries)
    stmt = select(Country).order_by(Country.code)
    if codes:
        stmt = stmt.where(Country.code.in_(codes))
    country_rows = db.scalars(stmt).all()

    series: list[CurveSeries] = []
    for country in country_rows:
        points = curve_points_at(db, country.code, as_of)
        if not points:
            continue
        series.append(
            CurveSeries(
                country_code=country.code,
                country_name=country.name,
                points=[
                    CurvePointOut(tenor_months=tenor, ytm=round(ytm, 6))
                    for tenor, ytm in sorted(points)
                ],
            )
        )
    return CurveResponse(as_of=as_of, series=series)


def _period_label(period: str) -> str:
    return _PERIOD_LABELS.get(period.lower(), period)


def get_curve_evolution(
    db: Session,
    country_code: str = "IT",
    periods: str | None = None,
) -> CurveEvolutionResponse | None:
    code = country_code.strip().upper()
    country = db.get(Country, code)
    if country is None:
        return None

    source = _active_curve_source(db)
    if source is None:
        return CurveEvolutionResponse(
            country_code=code,
            country_name=country.name,
            as_of=None,
            snapshots=[],
            rows=[],
        )

    country_latest = db.scalar(
        select(func.max(CurvePoint.curve_date)).where(
            CurvePoint.source == source,
            CurvePoint.country_code == code,
        )
    )
    if country_latest is None:
        return CurveEvolutionResponse(
            country_code=code,
            country_name=country.name,
            as_of=None,
            snapshots=[],
            rows=[],
        )

    raw_periods = [
        item.strip().lower()
        for item in (periods or "today,1m,3m,6m,1y,5y").split(",")
        if item.strip()
    ]
    ordered_periods: list[str] = ["today"]
    for item in raw_periods:
        if item != "today" and item not in ordered_periods:
            ordered_periods.append(item)

    snapshots: list[CurveSnapshot] = []
    snapshot_maps: dict[str, dict[int, float]] = {}
    all_tenors: set[int] = set()

    for period in ordered_periods:
        if period == "today":
            target = country_latest
        elif period in SNAPSHOT_PERIODS:
            target = shift_months(country_latest, SNAPSHOT_PERIODS[period])
        else:
            try:
                target = date.fromisoformat(period)
            except ValueError:
                continue

        resolved_date = db.scalar(
            select(func.max(CurvePoint.curve_date)).where(
                CurvePoint.source == source,
                CurvePoint.country_code == code,
                CurvePoint.curve_date <= target,
                CurvePoint.curve_date >= target - timedelta(days=90),
            )
        )
        points = (
            curve_points_at(db, code, resolved_date)
            if resolved_date is not None
            else []
        )
        points = [(t, y) for t, y in points if 6 <= t <= 600]
        pt_map = {t: round(y, 6) for t, y in points}
        snapshot_maps[period] = pt_map
        all_tenors.update(pt_map.keys())
        snapshots.append(
            CurveSnapshot(
                period=period,
                label=_period_label(period),
                as_of=resolved_date,
                points=[
                    CurvePointOut(tenor_months=t, ytm=round(y, 6))
                    for t, y in points
                ],
            )
        )

    current_map = snapshot_maps.get("today", {})
    compare_periods = [snap.period for snap in snapshots if snap.period != "today"]
    rows: list[CurveShiftRow] = []
    for tenor in sorted(all_tenors):
        current_ytm = current_map.get(tenor)
        values: dict[str, float | None] = {}
        changes: dict[str, float | None] = {}
        for period in compare_periods:
            past_ytm = snapshot_maps.get(period, {}).get(tenor)
            values[period] = past_ytm
            changes[period] = yield_change_bps(current_ytm, past_ytm)
        rows.append(
            CurveShiftRow(
                tenor_months=tenor,
                current_ytm=current_ytm,
                values=values,
                changes_bps=changes,
            )
        )

    return CurveEvolutionResponse(
        country_code=code,
        country_name=country.name,
        as_of=country_latest,
        snapshots=snapshots,
        rows=rows,
    )


def _curve_history(
    db: Session, country_code: str, tenor_months: int, start: date, end: date
) -> list[HistoryPoint]:
    source = _active_curve_source(db)
    if source is None:
        return []
    rows = db.scalars(
        select(CurvePoint)
        .where(
            CurvePoint.source == source,
            CurvePoint.country_code == country_code,
            CurvePoint.tenor_months == tenor_months,
            CurvePoint.curve_date >= start,
            CurvePoint.curve_date <= end,
        )
        .order_by(CurvePoint.curve_date.asc())
    ).all()
    if rows:
        return [
            HistoryPoint(date=row.curve_date, ytm=round(row.ytm, 6))
            for row in rows
        ]

    # Fallback: if the country has surrounding tenors (min < tenor < max),
    # interpolate smoothly along observed dates instead of dropping the series.
    all_rows = db.scalars(
        select(CurvePoint)
        .where(
            CurvePoint.source == source,
            CurvePoint.country_code == country_code,
            CurvePoint.curve_date <= end,
        )
        .order_by(CurvePoint.curve_date.asc())
    ).all()
    tenors = {row.tenor_months for row in all_rows}
    if not tenors or min(tenors) >= tenor_months or max(tenors) <= tenor_months:
        return []

    by_date: dict[date, list[tuple[int, float]]] = {}
    latest_by_tenor: dict[int, float] = {}
    for row in all_rows:
        if row.curve_date < start:
            latest_by_tenor[row.tenor_months] = row.ytm
        else:
            by_date.setdefault(row.curve_date, []).append((row.tenor_months, row.ytm))

    interpolated: list[HistoryPoint] = []
    for day in sorted(by_date):
        for t, y in by_date[day]:
            latest_by_tenor[t] = y
        obs_tenors = latest_by_tenor.keys()
        if min(obs_tenors) < tenor_months < max(obs_tenors):
            val = interpolate_yield(latest_by_tenor.items(), tenor_months)
            if val is not None:
                interpolated.append(HistoryPoint(date=day, ytm=round(val, 6)))
    return interpolated


def get_compare(
    db: Session,
    countries: str | None,
    tenor_months: int = 120,
    range_key: str = "1y",
    base: str = "DE",
) -> CompareResponse:
    as_of = resolve_curve_date(db, "today")
    if as_of is None:
        return CompareResponse(
            base=base.upper(), tenor_months=tenor_months, as_of=None, series=[], rows=[]
        )

    codes = _parse_countries(countries) or ["IT", "DE", "FR", "ES", "GR", "BE", "AT", "NL"]
    if base.upper() not in codes:
        codes.append(base.upper())

    months = RANGE_MONTHS.get(range_key, 12)
    start = shift_months(as_of, months) if months is not None else date(1990, 1, 1)

    base_yield = curve_yield_at(db, base.upper(), as_of, tenor_months)
    series: list[CompareSeries] = []
    rows: list[CompareRow] = []

    for code in codes:
        country = db.get(Country, code)
        if country is None:
            continue
        history = _curve_history(db, code, tenor_months, start, as_of)
        if not history:
            continue
        series.append(
            CompareSeries(
                country_code=code,
                country_name=country.name,
                points=history,
            )
        )
        current = history[-1]
        changes: dict[str, float | None] = {}
        for key, period_months in PERIODS.items():
            target = shift_months(as_of, period_months)
            prev_ytm = curve_yield_at(db, code, target, tenor_months)
            changes[key] = yield_change_bps(current.ytm, prev_ytm)
        rows.append(
            CompareRow(
                country_code=code,
                country_name=country.name,
                ytm=round(current.ytm, 6),
                spread_vs_base_bps=spread_bps(current.ytm, base_yield),
                change_1m_bps=changes["1m"],
                change_3m_bps=changes["3m"],
                change_6m_bps=changes["6m"],
                change_12m_bps=changes["12m"],
            )
        )

    rows.sort(key=lambda item: item.country_code)
    return CompareResponse(
        base=base.upper(),
        tenor_months=tenor_months,
        as_of=as_of,
        series=series,
        rows=rows,
    )


def get_spreads(
    db: Session, base: str = "DE", tenor_months: int = 120, date_expr: str = "today"
) -> SpreadResponse:
    as_of = resolve_curve_date(db, date_expr)
    base = base.upper()
    if as_of is None:
        return SpreadResponse(
            base=base, tenor_months=tenor_months, as_of=None, rows=[]
        )
    base_yield = curve_yield_at(db, base, as_of, tenor_months)
    rows: list[SpreadRow] = []
    for country in db.scalars(select(Country).order_by(Country.code)).all():
        ytm = curve_yield_at(db, country.code, as_of, tenor_months)
        if ytm is None:
            continue
        rows.append(
            SpreadRow(
                country_code=country.code,
                country_name=country.name,
                ytm=round(ytm, 6),
                spread_vs_base_bps=spread_bps(ytm, base_yield),
            )
        )
    rows.sort(key=lambda item: (item.spread_vs_base_bps is None, item.spread_vs_base_bps or 0))
    return SpreadResponse(
        base=base, tenor_months=tenor_months, as_of=as_of, rows=rows
    )


_TENOR_RE = re.compile(
    r"(?<!\w)(?P<value>\d+(?:\.\d+)?)\s*(?P<unit>y|yr|yrs|year|years|anni|anno|m|mo|month|months|mesi|mese)\b",
    re.IGNORECASE,
)


def _detect_country(query: str) -> str | None:
    lowered = query.lower()
    for alias, code in COUNTRY_ALIASES.items():
        if alias in lowered:
            return code
    for code in ("IT", "DE", "FR", "ES", "GR", "BE", "AT", "NL"):
        if re.search(rf"\b{code.lower()}\b", lowered):
            return code
    return None


def _detect_tenor_months(query: str) -> int | None:
    match = _TENOR_RE.search(query)
    if not match:
        return None
    value = float(match.group("value"))
    unit = match.group("unit").lower()
    if unit.startswith("y") or unit in {"anni", "anno"}:
        return int(round(value * 12))
    return int(round(value))


def search_bonds(db: Session, query: str, limit: int = 25) -> list[SearchResult]:
    term = query.strip()
    if not term:
        return []

    lowered = term.lower()
    as_of = latest_quote_date(db) or date.today()
    quote_source = _active_quote_source(db)
    stmt = (
        select(Bond, Country)
        .join(Country, Bond.country_code == Country.code)
        .where(Bond.maturity_date > as_of)
    )
    if quote_source is not None:
        active_bond_ids = (
            select(BondQuote.bond_id)
            .where(BondQuote.source == quote_source)
            .distinct()
        )
        stmt = stmt.where(Bond.id.in_(active_bond_ids))
    pairs = db.execute(stmt).all()

    def _to_result(bond: Bond, country: Country) -> SearchResult:
        return SearchResult(
            isin=bond.isin,
            name=bond.name,
            country_code=bond.country_code,
            country_name=country.name,
            maturity_date=bond.maturity_date,
            tenor_months=_effective_tenor_months(bond, as_of),
        )

    # 1. Direct ISIN match (exact, prefix, or substring)
    isin_matches = [
        _to_result(bond, country)
        for bond, country in pairs
        if lowered in bond.isin.lower()
    ]
    if isin_matches:
        isin_matches.sort(
            key=lambda item: (
                0 if item.isin.lower() == lowered else 1,
                0 if item.isin.lower().startswith(lowered) else 1,
                item.country_code,
                item.tenor_months,
            )
        )
        return isin_matches[:limit]

    # 2. Country and/or tenor semantic search (e.g. "Italy 3Y", "DE 10Y")
    country_code = _detect_country(term)
    tenor = _detect_tenor_months(term)
    if country_code is not None or tenor is not None:
        results = [
            _to_result(bond, country)
            for bond, country in pairs
            if country_code is None or bond.country_code == country_code
        ]
        if tenor is not None:
            results.sort(
                key=lambda item: (
                    0 if lowered in item.name.lower() else 1,
                    abs(item.tenor_months - tenor),
                    item.country_code,
                )
            )
        else:
            results.sort(key=lambda item: (item.country_code, item.tenor_months))
        return results[:limit]

    # 3. Bond/country name text search
    tokens = [tok for tok in lowered.split() if tok]
    text_matches = [
        _to_result(bond, country)
        for bond, country in pairs
        if all(
            tok in f"{bond.isin} {bond.name} {country.name}".lower()
            for tok in tokens
        )
    ]
    text_matches.sort(key=lambda item: (item.country_code, item.tenor_months))
    return text_matches[:limit]


def get_meta(db: Session) -> MetaResponse:
    active_source = (
        _active_quote_source(db)
        or _active_curve_source(db)
        or settings.data_source
        or "fixtures"
    )
    last_run = db.scalars(
        select(IngestionRun)
        .where(IngestionRun.source == active_source)
        .order_by(IngestionRun.started_at.desc())
        .limit(1)
    ).first()
    if last_run is None:
        last_run = db.scalars(
            select(IngestionRun).order_by(IngestionRun.started_at.desc()).limit(1)
        ).first()

    quote_source = _active_quote_source(db)
    curve_source = _active_curve_source(db)
    if quote_source is not None:
        bonds_count = (
            db.scalar(
                select(func.count(func.distinct(BondQuote.bond_id))).where(
                    BondQuote.source == quote_source
                )
            )
            or 0
        )
        quotes_count = (
            db.scalar(
                select(func.count())
                .select_from(BondQuote)
                .where(BondQuote.source == quote_source)
            )
            or 0
        )
    else:
        bonds_count = db.scalar(select(func.count()).select_from(Bond)) or 0
        quotes_count = db.scalar(select(func.count()).select_from(BondQuote)) or 0

    if curve_source is not None:
        curve_count = (
            db.scalar(
                select(func.count())
                .select_from(CurvePoint)
                .where(CurvePoint.source == curve_source)
            )
            or 0
        )
    else:
        curve_count = db.scalar(select(func.count()).select_from(CurvePoint)) or 0

    return MetaResponse(
        data_source=active_source,
        first_quote_date=earliest_quote_date(db),
        last_quote_date=latest_quote_date(db),
        first_curve_date=earliest_curve_date(db),
        last_curve_date=latest_curve_date(db),
        last_run=last_run.started_at if last_run else None,
        last_run_status=last_run.status if last_run else None,
        bonds=bonds_count,
        quotes=quotes_count,
        curve_points=curve_count,
    )
