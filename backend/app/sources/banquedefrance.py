"""Banque de France Webstat adapter (French OAT constant-maturity TEC yields).

Fetches daily French government bond constant-maturity yields (OAT TEC:
1Y, 2Y, 3Y, 5Y, 7Y, 10Y, 15Y, 20Y, 25Y, 30Y) from Banque de France Webstat.

By default, uses Banque de France's official public Open Data CSV export
(registered on data.gouv.fr under `webstat-fm-1`), which requires no API key.
When `WEBSTAT_API_KEY` is configured in `.env`, queries the authenticated
Webstat Opendatasoft Explore API v2.1 (`observations` dataset) in a single
batched request and automatically falls back to the public CSV export on auth
or lookup errors.
"""

from __future__ import annotations

import csv
import logging
import time
from collections.abc import Iterable
from datetime import date

import httpx

from ..config import settings
from .base import CurveObservation, SourceAdapter

logger = logging.getLogger("telebond.banquedefrance")

WEBSTAT_CSV_BASE = (
    "https://webstat.banque-france.fr/export/csv/en/catalogue/fm"
)
WEBSTAT_API_EXPORT = (
    "https://webstat.banque-france.fr/api/explore/v2.1"
    "/catalog/datasets/observations/exports/json"
)

TEC_SERIES: dict[str, int] = {
    "FM.D.FR.EUR.FR2.BB.FRMOYTEC1.HSTA": 12,
    "FM.D.FR.EUR.FR2.BB.FRMOYTEC2.HSTA": 24,
    "FM.D.FR.EUR.FR2.BB.FRMOYTEC3.HSTA": 36,
    "FM.D.FR.EUR.FR2.BB.FRMOYTEC5.HSTA": 60,
    "FM.D.FR.EUR.FR2.BB.FRMOYTEC7.HSTA": 84,
    "FM.D.FR.EUR.FR2.BB.FRMOYTEC10.HSTA": 120,
    "FM.D.FR.EUR.FR2.BB.FRMOYTEC15.HSTA": 180,
    "FM.D.FR.EUR.FR2.BB.FRMOYTEC20.HSTA": 240,
    "FM.D.FR.EUR.FR2.BB.FRMOYTEC25.HSTA": 300,
    "FM.D.FR.EUR.FR2.BB.FRMOYTEC30.HSTA": 360,
}


def parse_webstat_csv(
    lines: Iterable[str],
    tenor_months: int,
    *,
    start: date | None = None,
    end: date | None = None,
) -> list[CurveObservation]:
    """Parse Banque de France Webstat English CSV export stream.

    Supports early stop when streaming descending-sorted files past `start`.
    """
    reader = csv.reader(lines)
    header = next(reader, None)
    if not header:
        return []
    header[0] = header[0].lstrip("\ufeff")
    col_idx = {name.strip(): idx for idx, name in enumerate(header)}

    date_col = col_idx.get("time_period_start")
    if date_col is None:
        date_col = col_idx.get("time_period")
    val_col = col_idx.get("obs_value")
    if date_col is None or val_col is None:
        return []

    observations: list[CurveObservation] = []
    prev_date: date | None = None
    is_descending: bool | None = None

    for row in reader:
        if len(row) <= max(date_col, val_col):
            continue
        raw_date = row[date_col].strip()
        if not raw_date:
            continue
        try:
            obs_date = date.fromisoformat(raw_date[:10])
        except ValueError:
            continue

        if prev_date is not None and obs_date != prev_date and is_descending is None:
            is_descending = obs_date < prev_date
        prev_date = obs_date

        if start is not None and is_descending and obs_date < start:
            break
        if start is not None and obs_date < start:
            continue
        if end is not None and obs_date > end:
            continue

        raw_val = row[val_col].strip()
        if not raw_val:
            continue
        try:
            val = float(raw_val.replace(",", "."))
        except ValueError:
            continue
        if not (-5.0 <= val <= 25.0):
            continue

        observations.append(
            CurveObservation(
                country_code="FR",
                curve_date=obs_date,
                tenor_months=tenor_months,
                ytm=round(val, 6),
            )
        )
    return observations


def parse_webstat_records(
    records: list[dict], tenor_months: int | None = None
) -> list[CurveObservation]:
    """Parse Opendatasoft Webstat JSON export records."""
    observations: list[CurveObservation] = []
    for row in records:
        resolved_tenor = tenor_months
        if resolved_tenor is None:
            series_key = str(row.get("series_key") or "").strip()
            resolved_tenor = TEC_SERIES.get(series_key)
        if resolved_tenor is None:
            continue

        raw_date = (
            row.get("time_period_start")
            or row.get("time_period")
            or row.get("date")
        )
        raw_val = row.get("obs_value") if "obs_value" in row else row.get("value")
        if not raw_date or raw_val is None or raw_val == "":
            continue
        try:
            obs_date = date.fromisoformat(str(raw_date)[:10])
            val = float(str(raw_val).replace(",", "."))
        except (TypeError, ValueError):
            continue
        if not (-5.0 <= val <= 25.0):
            continue
        observations.append(
            CurveObservation(
                country_code="FR",
                curve_date=obs_date,
                tenor_months=resolved_tenor,
                ytm=round(val, 6),
            )
        )
    return observations


class BanqueDeFranceAdapter(SourceAdapter):
    name = "banquedefrance"
    provider_label = "Banque de France"

    def __init__(
        self,
        api_key: str | None = None,
        timeout: float = 60.0,
        retries: int = 3,
    ) -> None:
        self.api_key = (
            api_key if api_key is not None else settings.webstat_api_key
        ).strip()
        self.timeout = timeout
        self.retries = retries

    @property
    def has_api_key(self) -> bool:
        return bool(self.api_key)

    @property
    def configured(self) -> bool:
        return True

    def _fetch_api_json(
        self, client: httpx.Client, start: date, end: date
    ) -> list[CurveObservation]:
        keys_clause = ", ".join(f'"{key}"' for key in TEC_SERIES)
        where = (
            f"series_key IN ({keys_clause}) "
            f"AND time_period_start >= date'{start.isoformat()}' "
            f"AND time_period_start <= date'{end.isoformat()}'"
        )
        headers = {"Authorization": f"Apikey {self.api_key}"}
        params = {
            "where": where,
            "order_by": "time_period_start desc",
            "limit": -1,
        }
        last_error: Exception | None = None
        for attempt in range(1, self.retries + 1):
            try:
                response = client.get(
                    WEBSTAT_API_EXPORT, headers=headers, params=params
                )
                response.raise_for_status()
                data = response.json()
                if not isinstance(data, list):
                    return []
                return [
                    obs
                    for obs in parse_webstat_records(data)
                    if start <= obs.curve_date <= end
                ]
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = exc
                if attempt < self.retries:
                    time.sleep(attempt * 2)
        assert last_error is not None
        raise last_error

    def _fetch_public_csv(
        self, client: httpx.Client, start: date, end: date
    ) -> list[CurveObservation]:
        observations: list[CurveObservation] = []
        for series_key, tenor_months in TEC_SERIES.items():
            url = f"{WEBSTAT_CSV_BASE}/{series_key}"
            last_error: Exception | None = None
            for attempt in range(1, self.retries + 1):
                try:
                    with client.stream("GET", url) as response:
                        if response.status_code == 404:
                            last_error = None
                            break
                        response.raise_for_status()
                        observations.extend(
                            parse_webstat_csv(
                                response.iter_lines(),
                                tenor_months,
                                start=start,
                                end=end,
                            )
                        )
                        last_error = None
                        break
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    last_error = exc
                    if attempt < self.retries:
                        time.sleep(attempt * 2)
                except httpx.HTTPStatusError as exc:
                    if exc.response.status_code >= 500 and attempt < self.retries:
                        last_error = exc
                        time.sleep(attempt * 2)
                    else:
                        raise
            if last_error is not None:
                raise last_error
        return observations

    def fetch_curve(self, start: date, end: date) -> list[CurveObservation]:
        with httpx.Client(timeout=self.timeout, follow_redirects=True) as client:
            if self.has_api_key:
                try:
                    observations = self._fetch_api_json(client, start, end)
                    if observations:
                        return observations
                except httpx.HTTPStatusError as exc:
                    logger.warning(
                        "Webstat API returned HTTP %s; falling back to public CSV export",
                        exc.response.status_code,
                    )
            return self._fetch_public_csv(client, start, end)
