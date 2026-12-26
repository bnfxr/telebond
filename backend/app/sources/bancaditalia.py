"""Banca d'Italia Infostat A2A adapter (Italian BTP & BOT yields).

Fetches official Italian government bond yields directly from Banca d'Italia's
keyless Infostat A2A CSV-ZIP service (history back to 1988–1993):
- BMK0200: Daily gross yields of benchmark BTPs (3Y, 5Y, 10Y, 30Y).
- BOT0100: Fortnightly BOT auction gross allotment rates (6M, 12M).
"""

from __future__ import annotations

import csv
import io
import time
import zipfile
from datetime import date

import httpx

from .base import CurveObservation, SourceAdapter

BDI_A2A_BASE = (
    "https://a2a.bancaditalia.it/infostat/dataservices/export"
    "/EN/CSV/DATA/CUBE/BANKITALIA/DIFF"
)

BMK_COLUMNS: dict[str, int] = {
    "MFN_BMK.D.020.922.0.EUR.203": 36,   # 3-year BTP
    "MFN_BMK.D.020.922.0.EUR.205": 60,   # 5-year BTP
    "MFN_BMK.D.020.922.0.EUR.210": 120,  # 10-year BTP
    "MFN_BMK.D.020.922.0.EUR.230": 360,  # 30-year BTP
}

BOT_COLUMNS: dict[str, int] = {
    "MFN_BOT.24.001.4.922": 6,    # 6-month BOT gross allotment rate
    "MFN_BOT.24.001.20.922": 12,  # 12-month BOT gross allotment rate
}


def _parse_bdi_date(raw: str) -> date | None:
    cleaned = raw.strip().replace("/", "-")
    try:
        return date.fromisoformat(cleaned)
    except ValueError:
        return None


def parse_bdi_csv(
    text: str, column_tenors: dict[str, int]
) -> list[CurveObservation]:
    """Parse semicolon-delimited Banca d'Italia Infostat CSV data."""
    cleaned_text = text.lstrip("\ufeff")
    reader = csv.DictReader(io.StringIO(cleaned_text), delimiter=";")
    observations: list[CurveObservation] = []
    for row in reader:
        raw_date = row.get("DATA_OSS")
        if not raw_date:
            continue
        obs_date = _parse_bdi_date(raw_date)
        if obs_date is None:
            continue
        for col, tenor_months in column_tenors.items():
            raw_val = (row.get(col) or "").strip()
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
                    country_code="IT",
                    curve_date=obs_date,
                    tenor_months=tenor_months,
                    ytm=round(val, 6),
                )
            )
    return observations


def extract_csv_from_zip(raw_bytes: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as archive:
        for name in archive.namelist():
            if name.lower().endswith(".csv"):
                return archive.read(name).decode("utf-8", errors="replace")
    raise RuntimeError("Banca d'Italia ZIP contained no CSV file")


class BancaDItaliaAdapter(SourceAdapter):
    name = "bancaditalia"
    provider_label = "Banca d'Italia"

    def __init__(self, timeout: float = 45.0, retries: int = 3) -> None:
        self.timeout = timeout
        self.retries = retries

    def _fetch_cube_csv(self, client: httpx.Client, cube_id: str) -> str:
        url = f"{BDI_A2A_BASE}/{cube_id}"
        last_error: Exception | None = None
        for attempt in range(1, self.retries + 1):
            try:
                response = client.get(url)
                response.raise_for_status()
                return extract_csv_from_zip(response.content)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = exc
                if attempt < self.retries:
                    time.sleep(attempt * 2)
        assert last_error is not None
        raise last_error

    def fetch_curve(self, start: date, end: date) -> list[CurveObservation]:
        observations: list[CurveObservation] = []
        with httpx.Client(timeout=self.timeout, follow_redirects=True) as client:
            bmk_csv = self._fetch_cube_csv(client, "BMK0200")
            observations.extend(parse_bdi_csv(bmk_csv, BMK_COLUMNS))

            bot_csv = self._fetch_cube_csv(client, "BOT0100")
            observations.extend(parse_bdi_csv(bot_csv, BOT_COLUMNS))

        return [
            obs
            for obs in observations
            if start <= obs.curve_date <= end
        ]
