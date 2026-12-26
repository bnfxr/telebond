"""ECB Data Portal adapter (10-year government bond yields).

The ECB publishes long-term (10-year) government bond yields for all euro-area
countries. This adapter is the official fallback/validation source. It only
provides the 10Y point, so the full ladder still needs actual bonds or national
curve providers.
"""

from __future__ import annotations

import calendar
import csv
import io
import time
from datetime import date, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Country, CurvePoint, IngestionRun
from ..timeutils import utcnow
from .base import CurveObservation, SourceAdapter

ECB_BASE = "https://data-api.ecb.europa.eu/service/data/IRS"
COUNTRIES = ["IT", "DE", "FR", "ES", "GR", "BE", "AT", "NL"]


def _series_key(freq: str, country: str) -> str:
    return f"{freq}.{country}.L.L40.CI.0000.EUR.N.Z"


def _parse_period(raw_date: str) -> date:
    raw_date = raw_date.strip()
    if len(raw_date) == 7 and raw_date[4] == "-":
        year, month = int(raw_date[:4]), int(raw_date[5:7])
        last_day = calendar.monthrange(year, month)[1]
        return date(year, month, last_day)
    return date.fromisoformat(raw_date)


def _parse_csv(text: str) -> list[tuple[date, float]]:
    reader = csv.DictReader(io.StringIO(text))
    points: list[tuple[date, float]] = []
    for row in reader:
        raw_date = row.get("TIME_PERIOD")
        raw_value = row.get("OBS_VALUE")
        if not raw_date or not raw_value:
            continue
        try:
            points.append((_parse_period(raw_date), float(raw_value)))
        except ValueError:
            continue
    return points


def _parse_multi_country_csv(text: str) -> list[tuple[str, date, float]]:
    reader = csv.DictReader(io.StringIO(text))
    points: list[tuple[str, date, float]] = []
    for row in reader:
        country = (row.get("REF_AREA") or "").strip().upper()
        raw_date = row.get("TIME_PERIOD")
        raw_value = row.get("OBS_VALUE")
        if not country or not raw_date or not raw_value:
            continue
        try:
            points.append((country, _parse_period(raw_date), float(raw_value)))
        except ValueError:
            continue
    return points


class EcbAdapter(SourceAdapter):
    name = "ecb"

    def __init__(self, timeout: float = 45.0, retries: int = 3) -> None:
        self.timeout = timeout
        self.retries = retries

    def _get_with_retry(
        self, client: httpx.Client, url: str, params: dict[str, str]
    ) -> httpx.Response:
        last_error: Exception | None = None
        for attempt in range(1, self.retries + 1):
            try:
                response = client.get(url, params=params)
                response.raise_for_status()
                return response
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = exc
                if attempt < self.retries:
                    time.sleep(attempt * 2)
        assert last_error is not None
        raise last_error

    def fetch_curve(self, start: date, end: date) -> list[CurveObservation]:
        country_expr = "+".join(COUNTRIES)
        url = f"{ECB_BASE}/{_series_key('M', country_expr)}"
        params = {"format": "csvdata", "startPeriod": start.strftime("%Y-%m")}
        with httpx.Client(timeout=self.timeout, follow_redirects=True) as client:
            response = self._get_with_retry(client, url, params)
        allowed = set(COUNTRIES)
        observations: list[CurveObservation] = []
        for country, day, value in _parse_multi_country_csv(response.text):
            if country in allowed and start <= day <= end:
                observations.append(
                    CurveObservation(
                        country_code=country,
                        curve_date=day,
                        tenor_months=120,
                        ytm=round(value, 6),
                    )
                )
        return observations


def _ensure_country(db: Session, code: str) -> None:
    if db.get(Country, code) is None:
        names = {
            "IT": "Italy",
            "DE": "Germany",
            "FR": "France",
            "ES": "Spain",
            "GR": "Greece",
            "BE": "Belgium",
            "AT": "Austria",
            "NL": "Netherlands",
        }
        db.add(Country(code=code, name=names.get(code, code), currency="EUR"))
        db.commit()


def ingest_ecb(db: Session, months: int = 24) -> int:
    end = date.today()
    start = end - timedelta(days=months * 31)
    adapter = EcbAdapter()
    observations = adapter.fetch_curve(start, end)
    if not observations:
        raise RuntimeError("ECB returned no observations")

    for code in COUNTRIES:
        _ensure_country(db, code)

    existing = {
        (row.country_code, row.curve_date, row.tenor_months, row.source)
        for row in db.scalars(
            select(CurvePoint).where(CurvePoint.source == "ecb")
        ).all()
    }
    inserted = 0
    for obs in observations:
        key = (obs.country_code, obs.curve_date, obs.tenor_months, "ecb")
        if key in existing:
            continue
        existing.add(key)
        db.add(
            CurvePoint(
                country_code=obs.country_code,
                curve_date=obs.curve_date,
                tenor_months=obs.tenor_months,
                ytm=obs.ytm,
                source="ecb",
            )
        )
        inserted += 1
    db.commit()
    return inserted


def run(db: Session, months: int = 24) -> int:
    run_row = IngestionRun(source="ecb", started_at=utcnow())
    db.add(run_row)
    db.commit()
    try:
        rows = ingest_ecb(db, months=months)
        run_row.status = "ok"
        run_row.rows = rows
        run_row.finished_at = utcnow()
        db.commit()
        return rows
    except Exception as exc:
        run_row.status = "error"
        run_row.error = str(exc)
        run_row.finished_at = utcnow()
        db.commit()
        raise
