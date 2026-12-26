from datetime import date, datetime

from pydantic import BaseModel, ConfigDict


class CountryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    name: str
    currency: str


class BondInfo(BaseModel):
    isin: str
    name: str
    country_code: str
    country_name: str
    coupon: float
    maturity_date: date
    tenor_months: int


class QuotePoint(BaseModel):
    date: date
    price: float
    ytm: float


class PeriodStat(BaseModel):
    period: str
    date: date | None
    price: float | None
    ytm: float | None
    yield_change_bps: float | None
    price_change_pct: float | None


class LadderRow(BaseModel):
    isin: str
    name: str
    country_code: str
    country_name: str
    coupon: float
    maturity_date: date
    tenor_months: int
    price: float | None
    ytm: float | None
    spread_vs_de_bps: float | None
    change_1m_bps: float | None
    change_3m_bps: float | None
    change_6m_bps: float | None
    change_12m_bps: float | None
    price_change_1m_pct: float | None
    price_change_3m_pct: float | None
    price_change_6m_pct: float | None
    price_change_12m_pct: float | None
    as_of: date | None


class LadderResponse(BaseModel):
    as_of: date | None
    count: int
    rows: list[LadderRow]


class BondDetailResponse(BaseModel):
    bond: BondInfo
    as_of: date | None
    current_price: float | None
    current_ytm: float | None
    spread_vs_de_bps: float | None
    stats: list[PeriodStat]
    history: list[QuotePoint]


class CurvePointOut(BaseModel):
    tenor_months: int
    ytm: float


class CurveSeries(BaseModel):
    country_code: str
    country_name: str
    points: list[CurvePointOut]


class CurveResponse(BaseModel):
    as_of: date | None
    series: list[CurveSeries]


class CurveSnapshot(BaseModel):
    period: str
    label: str
    as_of: date | None
    points: list[CurvePointOut]


class CurveShiftRow(BaseModel):
    tenor_months: int
    current_ytm: float | None
    values: dict[str, float | None]
    changes_bps: dict[str, float | None]


class CurveEvolutionResponse(BaseModel):
    country_code: str
    country_name: str
    as_of: date | None
    snapshots: list[CurveSnapshot]
    rows: list[CurveShiftRow]


class HistoryPoint(BaseModel):
    date: date
    ytm: float


class CompareSeries(BaseModel):
    country_code: str
    country_name: str
    points: list[HistoryPoint]


class CompareRow(BaseModel):
    country_code: str
    country_name: str
    ytm: float | None
    spread_vs_base_bps: float | None
    change_1m_bps: float | None
    change_3m_bps: float | None
    change_6m_bps: float | None
    change_12m_bps: float | None


class CompareResponse(BaseModel):
    base: str
    tenor_months: int
    as_of: date | None
    series: list[CompareSeries]
    rows: list[CompareRow]


class SpreadRow(BaseModel):
    country_code: str
    country_name: str
    ytm: float | None
    spread_vs_base_bps: float | None


class SpreadResponse(BaseModel):
    base: str
    tenor_months: int
    as_of: date | None
    rows: list[SpreadRow]


class SearchResult(BaseModel):
    isin: str
    name: str
    country_code: str
    country_name: str
    maturity_date: date
    tenor_months: int


class MetaResponse(BaseModel):
    data_source: str
    first_quote_date: date | None = None
    last_quote_date: date | None
    first_curve_date: date | None = None
    last_curve_date: date | None
    last_run: datetime | None
    last_run_status: str | None
    bonds: int
    quotes: int
    curve_points: int
