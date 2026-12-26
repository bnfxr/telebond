"""Deutsche Bundesbank SDMX adapter (German Federal securities yield curve).

Fetches daily Svensson-estimated term-structure yields (BBSIS dataflow) for
listed German Federal securities across 6M–30Y maturities (history back to
1997). Public, official, and requires no API key.
"""

from __future__ import annotations

import csv
import io
import re
import time
from datetime import date

import httpx

from .base import CurveObservation, SourceAdapter

BUNDESBANK_BASE = "https://api.statistiken.bundesbank.de/rest/data/BBSIS"
TENOR_CODES: dict[str, int] = {
    "R005X": 6,
    "R01XX": 12,
    "R02XX": 24,
    "R03XX": 36,
    "R05XX": 60,
    "R07XX": 84,
    "R10XX": 120,
    "R15XX": 180,
    "R20XX": 240,
    "R25XX": 300,
    "R30XX": 360,
}

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_CODE_RE = re.compile(r"\.(R\d{2}(?:XX|5X))\.")


def _parse_number(raw: str) -> float | None:
    cleaned = raw.strip().replace(",", ".")
    if not cleaned or cleaned == ".":
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def parse_bbsis_csv(text: str) -> list[CurveObservation]:
    """Parse Bundesbank semicolon-delimited BBSIS CSV output."""
    cleaned_text = text.lstrip("\ufeff")
    reader = csv.reader(io.StringIO(cleaned_text), delimiter=";")
    rows = list(reader)
    if not rows:
        return []

    header = rows[0]
    col_tenors: list[tuple[int, int]] = []
    for idx, col in enumerate(header):
        if idx == 0 or col.endswith("_FLAGS"):
            continue
        match = _CODE_RE.search(col)
        if match and match.group(1) in TENOR_CODES:
            col_tenors.append((idx, TENOR_CODES[match.group(1)]))

    if not col_tenors:
        return []

    observations: list[CurveObservation] = []
    for row in rows[1:]:
        if not row:
            continue
        raw_date = row[0].strip()
        if not _DATE_RE.match(raw_date):
            continue
        try:
            obs_date = date.fromisoformat(raw_date)
        except ValueError:
            continue
        for idx, tenor_months in col_tenors:
            if idx >= len(row):
                continue
            val = _parse_number(row[idx])
            if val is None or not (-5.0 <= val <= 25.0):
                continue
            observations.append(
                CurveObservation(
                    country_code="DE",
                    curve_date=obs_date,
                    tenor_months=tenor_months,
                    ytm=round(val, 6),
                )
            )
    return observations


class BundesbankAdapter(SourceAdapter):
    name = "bundesbank"
    provider_label = "Bundesbank"

    def __init__(self, timeout: float = 60.0, retries: int = 3) -> None:
        self.timeout = timeout
        self.retries = retries

    def fetch_curve(self, start: date, end: date) -> list[CurveObservation]:
        codes = "+".join(TENOR_CODES.keys())
        key = f"D.I.ZST.ZI.EUR.S1311.B.A604.{codes}.R.A.A._Z._Z.A"
        url = f"{BUNDESBANK_BASE}/{key}"
        params = {
            "format": "csv",
            "startPeriod": start.isoformat(),
            "endPeriod": end.isoformat(),
        }
        last_error: Exception | None = None
        text = ""
        with httpx.Client(timeout=self.timeout, follow_redirects=True) as client:
            for attempt in range(1, self.retries + 1):
                try:
                    response = client.get(url, params=params)
                    response.raise_for_status()
                    text = response.text
                    last_error = None
                    break
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    last_error = exc
                    if attempt < self.retries:
                        time.sleep(attempt * 2)
        if last_error is not None:
            raise last_error
        return [
            obs
            for obs in parse_bbsis_csv(text)
            if start <= obs.curve_date <= end
        ]
