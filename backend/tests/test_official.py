import io
import zipfile
from datetime import date

import pytest

from app.config import settings
from app.services import queries
from app.sources import (
    bancaditalia,
    banquedefrance,
    bde,
    bundesbank,
    ecb,
    official,
)
from app.sources.base import CurveObservation


def test_parse_bbsis_csv():
    csv_text = (
        '\ufeff"";BBSIS.D.I.ZST.ZI.EUR.S1311.B.A604.R005X.R.A.A._Z._Z.A;'
        "BBSIS.D.I.ZST.ZI.EUR.S1311.B.A604.R005X.R.A.A._Z._Z.A_FLAGS;"
        "BBSIS.D.I.ZST.ZI.EUR.S1311.B.A604.R01XX.R.A.A._Z._Z.A;"
        "BBSIS.D.I.ZST.ZI.EUR.S1311.B.A604.R01XX.R.A.A._Z._Z.A_FLAGS;"
        "BBSIS.D.I.ZST.ZI.EUR.S1311.B.A604.R10XX.R.A.A._Z._Z.A;"
        "BBSIS.D.I.ZST.ZI.EUR.S1311.B.A604.R10XX.R.A.A._Z._Z.A_FLAGS\n"
        '"";Desc 6M;;Desc 1Y;;Desc 10Y;\n'
        "2026-12-17;2,85;;2,99;;3,21;\n"
        "2026-12-18;.;;.;;3,25;\n"
    )
    obs = bundesbank.parse_bbsis_csv(csv_text)
    assert obs == [
        CurveObservation("DE", date(2026, 12, 17), 6, 2.85),
        CurveObservation("DE", date(2026, 12, 17), 12, 2.99),
        CurveObservation("DE", date(2026, 12, 17), 120, 3.21),
        CurveObservation("DE", date(2026, 12, 18), 120, 3.25),
    ]


def test_parse_bde_csv():
    csv_text = (
        '"CODIGO",A,B,C,D,E\n'
        '"NUMERO",1,2,3,4,5\n'
        '"ALIAS DE LA SERIE","TI_1_3.2","TI_1_3.4","TI_1_3.6","TI_1_3.11","TI_1_3.12"\n'
        '"DESCRIPCION","6M","1Y","1-2Y","10Y","15Y"\n'
        '"UNIDADES","%","%","%","%","%"\n'
        '"FRECUENCIA","DIARIA","DIARIA","DIARIA","DIARIA","DIARIA"\n'
        '"15 DIC 2026",2.868,3.019,3.045,3.654,"_" \n'
        '"16 DIC 2026",_,3.013,3.038,3.641,3.942\n'
        '"FUENTE","","","","",""\n'
    )
    obs = bde.parse_bde_csv(csv_text)
    assert obs == [
        CurveObservation("ES", date(2026, 12, 15), 6, 2.868),
        CurveObservation("ES", date(2026, 12, 15), 12, 3.019),
        CurveObservation("ES", date(2026, 12, 15), 24, 3.045),
        CurveObservation("ES", date(2026, 12, 15), 120, 3.654),
        CurveObservation("ES", date(2026, 12, 16), 12, 3.013),
        CurveObservation("ES", date(2026, 12, 16), 24, 3.038),
        CurveObservation("ES", date(2026, 12, 16), 120, 3.641),
        CurveObservation("ES", date(2026, 12, 16), 180, 3.942),
    ]

    monthly_30y = (
        '"CODIGO",A\n'
        '"NUMERO",1\n'
        '"ALIAS DE LA SERIE","BE_22_7.14"\n'
        '"DESCRIPCION","30Y"\n'
        '"UNIDADES","Porcentaje"\n'
        '"FRECUENCIA","MENSUAL"\n'
        '"NOV 2026",4.41\n'
        '"FUENTE",""\n'
    )
    obs_30y = bde.parse_bde_csv(monthly_30y, bde.BE2207_ALIAS_TENORS)
    assert obs_30y == [CurveObservation("ES", date(2026, 11, 30), 360, 4.41)]


def test_parse_bdi_csv_and_zip():
    bmk_csv = (
        '"DATA_OSS";"MFN_BMK.D.001A.922.0.EUR.9";"MFN_BMK.D.020.922.0.EUR.203";'
        '"MFN_BMK.D.020.922.0.EUR.210";"MFN_BMK.D.020.922.0.EUR.230"\n'
        '"2026/11/30";"";"3.49461";"4.41662";"4.90867"\n'
        '"2026/11/29";"";"";"";""\n'
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("BMK0200_DATA.csv", bmk_csv)
    extracted = bancaditalia.extract_csv_from_zip(buf.getvalue())
    obs = bancaditalia.parse_bdi_csv(extracted, bancaditalia.BMK_COLUMNS)
    assert obs == [
        CurveObservation("IT", date(2026, 11, 30), 36, 3.49461),
        CurveObservation("IT", date(2026, 11, 30), 120, 4.41662),
        CurveObservation("IT", date(2026, 11, 30), 360, 4.90867),
    ]

    bot_csv = (
        '"DATA_OSS";"MFN_BOT.24.001.4.922";"MFN_BOT.24.001.20.922"\n'
        '"2026/11/15";"3.051";"3.207"\n'
    )
    bot_obs = bancaditalia.parse_bdi_csv(bot_csv, bancaditalia.BOT_COLUMNS)
    assert bot_obs == [
        CurveObservation("IT", date(2026, 11, 15), 6, 3.051),
        CurveObservation("IT", date(2026, 11, 15), 12, 3.207),
    ]


def test_parse_webstat_csv_and_early_stop():
    consumed: list[str] = []

    def csv_stream():
        lines = [
            "\ufeffseries_key,time_period,time_period_start,time_period_end,obs_value,OBS_STATUS",
            "FM.D.FR.EUR.FR2.BB.FRMOYTEC10.HSTA,2026-12-23,2026-12-23,2026-12-23,4.656,A",
            "FM.D.FR.EUR.FR2.BB.FRMOYTEC10.HSTA,2026-12-20,2026-12-20,2026-12-20,,M",
            "FM.D.FR.EUR.FR2.BB.FRMOYTEC10.HSTA,2026-12-18,2026-12-18,2026-12-18,4.516,A",
            "FM.D.FR.EUR.FR2.BB.FRMOYTEC10.HSTA,2026-12-01,2026-12-01,2026-12-01,4.400,A",
            "FM.D.FR.EUR.FR2.BB.FRMOYTEC10.HSTA,2020-01-01,2020-01-01,2020-01-01,0.100,A",
        ]
        for line in lines:
            consumed.append(line)
            yield line

    obs = banquedefrance.parse_webstat_csv(
        csv_stream(),
        120,
        start=date(2026, 12, 15),
        end=date(2026, 12, 23),
    )
    assert obs == [
        CurveObservation("FR", date(2026, 12, 23), 120, 4.656),
        CurveObservation("FR", date(2026, 12, 18), 120, 4.516),
    ]
    # Stopped as soon as 2026-12-01 < start, never reading the 2020 row.
    assert len(consumed) == 5

    # Ascending input is also parsed without premature termination
    asc_lines = [
        "series_key,time_period_start,obs_value",
        "FM.D.FR.EUR.FR2.BB.FRMOYTEC2.HSTA,2026-12-01,3.30",
        "FM.D.FR.EUR.FR2.BB.FRMOYTEC2.HSTA,2026-12-18,3.45",
        "FM.D.FR.EUR.FR2.BB.FRMOYTEC2.HSTA,2026-12-23,3.515",
    ]
    asc_obs = banquedefrance.parse_webstat_csv(
        asc_lines, 24, start=date(2026, 12, 15), end=date(2026, 12, 23)
    )
    assert asc_obs == [
        CurveObservation("FR", date(2026, 12, 18), 24, 3.45),
        CurveObservation("FR", date(2026, 12, 23), 24, 3.515),
    ]


def test_parse_webstat_records_and_adapter_flags():
    adapter = banquedefrance.BanqueDeFranceAdapter(api_key="")
    assert adapter.configured
    assert not adapter.has_api_key

    keyed = banquedefrance.BanqueDeFranceAdapter(api_key="demo-key")
    assert keyed.configured
    assert keyed.has_api_key

    records = [
        {"time_period_start": "2026-12-17", "obs_value": 3.45},
        {"time_period": "2026-12-18", "value": "3.50"},
        {"time_period": "2026-12-18", "value": None},
    ]
    obs = banquedefrance.parse_webstat_records(records, 120)
    assert obs == [
        CurveObservation("FR", date(2026, 12, 17), 120, 3.45),
        CurveObservation("FR", date(2026, 12, 18), 120, 3.5),
    ]

    batched = [
        {
            "series_key": "FM.D.FR.EUR.FR2.BB.FRMOYTEC2.HSTA",
            "time_period_start": "2026-12-23",
            "obs_value": 3.515,
        },
        {
            "series_key": "FM.D.FR.EUR.FR2.BB.FRMOYTEC10.HSTA",
            "time_period_start": "2026-12-23",
            "obs_value": 4.656,
        },
        {
            "series_key": "UNKNOWN.SERIES",
            "time_period_start": "2026-12-23",
            "obs_value": 1.23,
        },
    ]
    assert banquedefrance.parse_webstat_records(batched) == [
        CurveObservation("FR", date(2026, 12, 23), 24, 3.515),
        CurveObservation("FR", date(2026, 12, 23), 120, 4.656),
    ]


def test_ingest_official_merges_isolates_and_interpolates(session, monkeypatch):
    monkeypatch.setattr(
        ecb.EcbAdapter,
        "fetch_curve",
        lambda self, s, e: [
            CurveObservation("DE", date(2026, 11, 30), 120, 3.29),
            CurveObservation("FR", date(2026, 11, 30), 120, 4.81),
            CurveObservation("IT", date(2026, 11, 30), 120, 4.50),
            CurveObservation("GR", date(2026, 11, 30), 120, 4.19),
        ],
    )
    monkeypatch.setattr(
        bundesbank.BundesbankAdapter,
        "fetch_curve",
        lambda self, s, e: [
            CurveObservation("DE", date(2026, 11, 30), 12, 3.00),
            CurveObservation("DE", date(2026, 11, 30), 24, 3.05),
            CurveObservation("DE", date(2026, 11, 30), 120, 3.25),
        ],
    )
    monkeypatch.setattr(
        bde.BdeAdapter,
        "fetch_curve",
        lambda self, s, e: [
            CurveObservation("ES", date(2026, 11, 30), 24, 3.10),
            CurveObservation("ES", date(2026, 11, 30), 120, 3.65),
        ],
    )
    monkeypatch.setattr(
        bancaditalia.BancaDItaliaAdapter,
        "fetch_curve",
        lambda self, s, e: [
            # Mixed frequency: 1Y BOT on Nov 15, 3Y & 10Y BTP on Nov 30
            CurveObservation("IT", date(2026, 11, 15), 12, 3.20),
            CurveObservation("IT", date(2026, 11, 30), 36, 3.50),
            CurveObservation("IT", date(2026, 11, 30), 120, 4.42),
        ],
    )
    monkeypatch.setattr(
        banquedefrance.BanqueDeFranceAdapter,
        "fetch_curve",
        lambda self, s, e: [
            CurveObservation("FR", date(2026, 11, 30), 24, 3.52),
            CurveObservation("FR", date(2026, 11, 30), 120, 4.66),
        ],
    )

    stats = official.ingest_official(session, months=1)
    assert stats["curve_points"] == 11
    assert stats["bonds"] == 11
    assert stats["quotes"] == 11

    # Replay is idempotent
    replay = official.ingest_official(session, months=1)
    assert replay["curve_points"] == 0
    assert replay["quotes"] == 0

    # Fixtures remain isolated
    monkeypatch.setattr(settings, "data_source", "fixtures")
    fx_ladder = queries.get_ladder(session, countries="DE")
    assert all(row.isin.startswith("DEMO") for row in fx_ladder.rows)

    # Official mode serves national data with precedence over ECB on overlap
    monkeypatch.setattr(settings, "data_source", "official")
    off_ladder = queries.get_ladder(session, countries="DE,FR,IT,ES,GR")
    assert all(row.isin.startswith("OFF") for row in off_ladder.rows)
    by_isin = {row.isin: row for row in off_ladder.rows}
    assert by_isin["OFFDE120M"].ytm == pytest.approx(3.25)
    assert by_isin["OFFFR120M"].ytm == pytest.approx(4.66)
    assert "Banque de France" in by_isin["OFFFR120M"].name
    assert by_isin["OFFIT120M"].ytm == pytest.approx(4.42)
    assert "Banca d'Italia" in by_isin["OFFIT120M"].name
    assert "ECB" in by_isin["OFFGR120M"].name

    # Mixed-frequency Italian curve retains 1Y BOT from Nov 15 on Nov 30
    it_curve = queries.get_curve(session, countries="IT")
    assert len(it_curve.series) == 1
    it_tenors = [pt.tenor_months for pt in it_curve.series[0].points]
    assert it_tenors == [12, 36, 120]

    # Compare at 2Y interpolates Italy (between 1Y=3.20 and 3Y=3.50 -> 3.35)
    # and does NOT fabricate a 2Y series for 10Y-only Greece.
    cmp_2y = queries.get_compare(session, countries="IT,DE,GR", tenor_months=24, range_key="1m")
    cmp_codes = {s.country_code for s in cmp_2y.series}
    assert cmp_codes == {"IT", "DE"}
    it_row = next(r for r in cmp_2y.rows if r.country_code == "IT")
    assert it_row.ytm == pytest.approx(3.35)

    # Search in official mode returns official bonds only
    search_it = queries.search_bonds(session, "Italy 3Y")
    assert search_it
    assert search_it[0].isin == "OFFIT036M"

    search_fr = queries.search_bonds(session, "France 2Y")
    assert search_fr
    assert search_fr[0].isin == "OFFFR024M"
