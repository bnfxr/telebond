"""Banco de España adapter (Spanish sovereign secondary market yields).

Fetches official Spanish sovereign yields directly from Banco de España CSV
files (public, official, no API key required):
- `ti_1_3.csv`: Daily Letras del Tesoro (6M, 1Y) and Bonos y Obligaciones del
  Estado (2Y, 3Y, 5Y, 10Y, 15Y), history back to 1987–1993.
- `be2207.csv`: Monthly Iberclear weighted-average secondary market yield for
  30Y Obligaciones del Estado (`BE_22_7.14`, 29.5–30.5Y), history from 2019.
"""

from __future__ import annotations

import calendar
import csv
import io
import logging
import time
from datetime import date

import httpx

from .base import CurveObservation, SourceAdapter

logger = logging.getLogger("telebond.bde")

BDE_TI_1_3_URL = (
    "https://www.bde.es/webbe/es/estadisticas/compartido/datos/csv/ti_1_3.csv"
)
BDE_BE_22_7_URL = (
    "https://www.bde.es/webbe/es/estadisticas/compartido/datos/csv/be2207.csv"
)

# Column aliases from row "ALIAS DE LA SERIE" in ti_1_3.csv:
# TI_1_3.2  -> Letras del tesoro, 6 Meses
# TI_1_3.4  -> Letras del tesoro, 1 Año
# TI_1_3.6  -> Bonos y obligaciones del Estado, De 1 a 2 años (~2Y)
# TI_1_3.8  -> Bonos y obligaciones del Estado, 3 Años
# TI_1_3.10 -> Bonos y obligaciones del Estado, 5 Años
# TI_1_3.11 -> Bonos y obligaciones del Estado, 10 Años
# TI_1_3.12 -> Bonos y obligaciones del Estado, 15 Años
ALIAS_TENORS: dict[str, int] = {
    "TI_1_3.2": 6,
    "TI_1_3.4": 12,
    "TI_1_3.6": 24,
    "TI_1_3.8": 36,
    "TI_1_3.10": 60,
    "TI_1_3.11": 120,
    "TI_1_3.12": 180,
}

# Column aliases from be2207.csv (monthly Boletín Estadístico Table 22.7):
# BE_22_7.14 -> Bonos y obligaciones del Estado, 29.5 to 30.5 years (30Y)
BE2207_ALIAS_TENORS: dict[str, int] = {
    "BE_22_7.14": 360,
}

_ES_MONTHS: dict[str, int] = {
    "ENE": 1,
    "FEB": 2,
    "MAR": 3,
    "ABR": 4,
    "MAY": 5,
    "JUN": 6,
    "JUL": 7,
    "AGO": 8,
    "SEP": 9,
    "OCT": 10,
    "NOV": 11,
    "DIC": 12,
}


def _parse_bde_date(raw: str) -> date | None:
    parts = raw.strip().upper().split()
    if len(parts) == 3:
        day_str, month_str, year_str = parts
        month = _ES_MONTHS.get(month_str)
        if month is None:
            return None
        try:
            return date(int(year_str), month, int(day_str))
        except ValueError:
            return None
    if len(parts) == 2:
        month_str, year_str = parts
        month = _ES_MONTHS.get(month_str)
        if month is None:
            return None
        try:
            year = int(year_str)
            last_day = calendar.monthrange(year, month)[1]
            return date(year, month, last_day)
        except ValueError:
            return None
    return None


def parse_bde_csv(
    text: str, alias_tenors: dict[str, int] | None = None
) -> list[CurveObservation]:
    """Parse Banco de España CSV text (`ti_1_3.csv` or `be2207.csv`) into observations."""
    mapping = alias_tenors if alias_tenors is not None else ALIAS_TENORS
    reader = csv.reader(io.StringIO(text))
    rows = list(reader)
    if len(rows) < 6:
        return []

    alias_row: list[str] | None = None
    data_start = 0
    for idx, row in enumerate(rows[:10]):
        if row and "ALIAS DE LA SERIE" in row[0].upper():
            alias_row = row
            data_start = idx + 1
            break
    if alias_row is None:
        return []

    col_tenors: list[tuple[int, int]] = []
    for idx, alias in enumerate(alias_row):
        key = alias.strip().upper()
        if key in mapping:
            col_tenors.append((idx, mapping[key]))
    if not col_tenors:
        return []

    observations: list[CurveObservation] = []
    for row in rows[data_start:]:
        if not row:
            continue
        obs_date = _parse_bde_date(row[0])
        if obs_date is None:
            continue
        for idx, tenor_months in col_tenors:
            if idx >= len(row):
                continue
            raw_val = row[idx].strip()
            if not raw_val or raw_val == "_":
                continue
            try:
                val = float(raw_val.replace(",", "."))
            except ValueError:
                continue
            if not (-5.0 <= val <= 25.0):
                continue
            observations.append(
                CurveObservation(
                    country_code="ES",
                    curve_date=obs_date,
                    tenor_months=tenor_months,
                    ytm=round(val, 6),
                )
            )
    return observations


class BdeAdapter(SourceAdapter):
    name = "bde"
    provider_label = "Banco de España"

    def __init__(self, timeout: float = 45.0, retries: int = 3) -> None:
        self.timeout = timeout
        self.retries = retries

    def _download_text(self, client: httpx.Client, url: str) -> str:
        last_error: Exception | None = None
        for attempt in range(1, self.retries + 1):
            try:
                response = client.get(url)
                response.raise_for_status()
                return response.content.decode("latin-1", errors="replace")
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = exc
                if attempt < self.retries:
                    time.sleep(attempt * 2)
        assert last_error is not None
        raise last_error

    def fetch_curve(self, start: date, end: date) -> list[CurveObservation]:
        observations: list[CurveObservation] = []
        with httpx.Client(timeout=self.timeout, follow_redirects=True) as client:
            daily_text = self._download_text(client, BDE_TI_1_3_URL)
            observations.extend(parse_bde_csv(daily_text, ALIAS_TENORS))

            try:
                long_text = self._download_text(client, BDE_BE_22_7_URL)
                observations.extend(parse_bde_csv(long_text, BE2207_ALIAS_TENORS))
            except Exception as exc:  # noqa: BLE001 - keep daily 6M-15Y if 30Y table fails
                logger.warning("Banco de España be2207.csv (30Y) failed: %s", exc)

        return [
            obs
            for obs in observations
            if start <= obs.curve_date <= end
        ]
