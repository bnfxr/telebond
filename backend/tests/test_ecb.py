from datetime import date

from app.models import CurvePoint
from app.sources import ecb
from app.sources.base import CurveObservation


def test_parse_csv_daily_and_monthly():
    csv_text = (
        "KEY,FREQ,TIME_PERIOD,OBS_VALUE\n"
        "IRS.D.IT,D,2026-05-15,3.45\n"
        "IRS.M.IT,M,2024-02,3.80\n"
        "IRS.M.IT,M,2026-04,3.60\n"
        "IRS.M.IT,M,bad-date,3.50\n"
        "IRS.M.IT,M,2026-06,\n"
    )
    points = ecb._parse_csv(csv_text)
    assert points == [
        (date(2026, 5, 15), 3.45),
        (date(2024, 2, 29), 3.80),
        (date(2026, 4, 30), 3.60),
    ]


def test_parse_multi_country_csv():
    csv_text = (
        "KEY,FREQ,REF_AREA,TIME_PERIOD,OBS_VALUE\n"
        "IRS.M.DE,M,DE,2026-10,2.95\n"
        "IRS.M.IT,M,IT,2026-11,4.497\n"
        "IRS.M.XX,M,,2026-11,1.0\n"
    )
    assert ecb._parse_multi_country_csv(csv_text) == [
        ("DE", date(2026, 10, 31), 2.95),
        ("IT", date(2026, 11, 30), 4.497),
    ]


def test_ingest_ecb_deduplicates_within_and_across_runs(session, monkeypatch):
    day = date(2026, 11, 28)
    sample = [
        CurveObservation(country_code="IT", curve_date=day, tenor_months=120, ytm=3.5),
        CurveObservation(country_code="IT", curve_date=day, tenor_months=120, ytm=3.5),
        CurveObservation(country_code="DE", curve_date=day, tenor_months=120, ytm=2.3),
    ]
    monkeypatch.setattr(ecb.EcbAdapter, "fetch_curve", lambda self, start, end: sample)

    first = ecb.ingest_ecb(session, months=1)
    assert first == 2

    second = ecb.ingest_ecb(session, months=1)
    assert second == 0

    stored = session.query(CurvePoint).filter(CurvePoint.source == "ecb").count()
    assert stored == 2


def test_curve_source_isolation(session, monkeypatch):
    from app.config import settings
    from app.services import queries

    later_day = date(2026, 11, 30)
    sample = [
        CurveObservation(country_code="IT", curve_date=later_day, tenor_months=120, ytm=4.5),
        CurveObservation(country_code="DE", curve_date=later_day, tenor_months=120, ytm=3.3),
    ]
    monkeypatch.setattr(ecb.EcbAdapter, "fetch_curve", lambda self, start, end: sample)
    ecb.ingest_ecb(session, months=1)

    monkeypatch.setattr(settings, "data_source", "fixtures")
    fx_curve = queries.get_curve(session, "IT,DE")
    assert fx_curve.as_of == date(2026, 11, 27)
    assert all(len(s.points) == 10 for s in fx_curve.series)

    monkeypatch.setattr(settings, "data_source", "ecb")
    ecb_curve = queries.get_curve(session, "IT,DE")
    assert ecb_curve.as_of == later_day
    assert all(len(s.points) == 1 for s in ecb_curve.series)
    de_series = next(s for s in ecb_curve.series if s.country_code == "DE")
    assert de_series.points[0].ytm == 3.3
