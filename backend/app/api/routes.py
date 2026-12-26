from __future__ import annotations

import csv
import io
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ..db import get_db
from ..schemas import (
    BondDetailResponse,
    CompareResponse,
    CountryOut,
    CurveEvolutionResponse,
    CurveResponse,
    LadderResponse,
    MetaResponse,
    QuotePoint,
    SearchResult,
    SpreadResponse,
)
from ..services import queries

public_router = APIRouter(prefix="/api", tags=["public"])
router = APIRouter(prefix="/api", tags=["data"])

DbSession = Annotated[Session, Depends(get_db)]


@public_router.get("/health")
def health() -> dict:
    return {"status": "ok"}


@router.get("/countries", response_model=list[CountryOut])
def countries(db: DbSession) -> list[CountryOut]:
    return queries.get_countries(db)


@router.get("/ladder", response_model=LadderResponse)
def ladder(
    db: DbSession,
    date_expr: Annotated[str, Query(alias="date")] = "today",
    countries: str | None = None,
    maturity_min: int = 6,
    maturity_max: int = 600,
) -> LadderResponse:
    return queries.get_ladder(
        db,
        date_expr=date_expr,
        countries=countries,
        maturity_min=maturity_min,
        maturity_max=maturity_max,
    )


@router.get("/bonds/{isin}", response_model=BondDetailResponse)
def bond_detail(
    isin: str,
    db: DbSession,
    range_key: Annotated[str, Query(alias="range")] = "1y",
) -> BondDetailResponse:
    detail = queries.get_bond_detail(db, isin, range_key=range_key)
    if detail is None:
        raise HTTPException(status_code=404, detail="Bond not found")
    return detail


@router.get("/bonds/{isin}/history", response_model=list[QuotePoint])
def bond_history(
    isin: str,
    db: DbSession,
    range_key: Annotated[str, Query(alias="range")] = "1y",
) -> list[QuotePoint]:
    detail = queries.get_bond_detail(db, isin, range_key=range_key)
    if detail is None:
        raise HTTPException(status_code=404, detail="Bond not found")
    return detail.history


@router.get("/curve", response_model=CurveResponse)
def curve(
    db: DbSession,
    countries: str | None = None,
    date_expr: Annotated[str, Query(alias="date")] = "today",
) -> CurveResponse:
    return queries.get_curve(db, countries=countries, date_expr=date_expr)


@router.get("/curve-evolution", response_model=CurveEvolutionResponse)
def curve_evolution(
    db: DbSession,
    country: str = "IT",
    periods: str | None = "today,1m,3m,6m,1y,5y",
) -> CurveEvolutionResponse:
    result = queries.get_curve_evolution(db, country_code=country, periods=periods)
    if result is None:
        raise HTTPException(status_code=404, detail="Country not found")
    return result


@router.get("/compare", response_model=CompareResponse)
def compare(
    db: DbSession,
    countries: str | None = None,
    tenor: int = 120,
    range_key: Annotated[str, Query(alias="range")] = "1y",
    base: str = "DE",
) -> CompareResponse:
    return queries.get_compare(
        db,
        countries=countries,
        tenor_months=tenor,
        range_key=range_key,
        base=base,
    )


@router.get("/spreads", response_model=SpreadResponse)
def spreads(
    db: DbSession,
    base: str = "DE",
    tenor: int = 120,
    date_expr: Annotated[str, Query(alias="date")] = "today",
) -> SpreadResponse:
    return queries.get_spreads(
        db, base=base, tenor_months=tenor, date_expr=date_expr
    )


@router.get("/search", response_model=list[SearchResult])
def search(
    db: DbSession,
    q: str = Query(..., min_length=1),
    limit: int = Query(25, ge=1, le=100),
) -> list[SearchResult]:
    return queries.search_bonds(db, q, limit=limit)


@router.get("/meta", response_model=MetaResponse)
def meta(db: DbSession) -> MetaResponse:
    return queries.get_meta(db)


@router.get("/export.csv")
def export_csv(
    db: DbSession,
    date_expr: Annotated[str, Query(alias="date")] = "today",
    countries: str | None = None,
    maturity_min: int = 6,
    maturity_max: int = 600,
) -> StreamingResponse:
    data = queries.get_ladder(
        db,
        date_expr=date_expr,
        countries=countries,
        maturity_min=maturity_min,
        maturity_max=maturity_max,
    )
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "country_code",
            "country_name",
            "isin",
            "name",
            "maturity_date",
            "tenor_months",
            "coupon",
            "price",
            "ytm",
            "spread_vs_de_bps",
            "change_1m_bps",
            "change_3m_bps",
            "change_6m_bps",
            "change_12m_bps",
            "price_change_1m_pct",
            "price_change_3m_pct",
            "price_change_6m_pct",
            "price_change_12m_pct",
            "as_of",
        ]
    )
    for row in data.rows:
        writer.writerow(
            [
                row.country_code,
                row.country_name,
                row.isin,
                row.name,
                row.maturity_date,
                row.tenor_months,
                row.coupon,
                row.price,
                row.ytm,
                row.spread_vs_de_bps,
                row.change_1m_bps,
                row.change_3m_bps,
                row.change_6m_bps,
                row.change_12m_bps,
                row.price_change_1m_pct,
                row.price_change_3m_pct,
                row.price_change_6m_pct,
                row.price_change_12m_pct,
                row.as_of,
            ]
        )
    buffer.seek(0)
    filename = f"telebond-ladder-{data.as_of or 'empty'}.csv"
    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
