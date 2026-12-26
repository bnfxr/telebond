# Data sources

TeleBond uses **official, keyless central-bank data feeds** (`DATA_SOURCE=official`)
as its primary live source layer, with Euro-era historical coverage starting from
**January 2001**.

## Adapters

| Adapter | What it provides |
|---|---|
| `official` | Unified institutional pipeline (no API keys required): DE daily `6M–30Y` (Bundesbank), FR daily `1Y–30Y` OAT TEC (Banque de France Webstat Open Data), ES daily `6M–15Y` + monthly `30Y` (Banco de España), IT daily `3Y/5Y/10Y/30Y` + fortnightly `6M/1Y` BOT (Banca d'Italia), all 8 countries `10Y` (ECB) |
| `fixtures` | Deterministic offline demo data for development and unit tests |
| `ecb` | Standalone ECB monthly `10Y` yields (`IRS`) for all 8 countries |

## Official institutional sources (`DATA_SOURCE=official`)

### National curve adapters

| Country | Provider | Adapter | Maturities & History | Auth |
|---|---|---|---|---|
| **Germany (DE)** | Deutsche Bundesbank (`BBSIS`) | `backend/app/sources/bundesbank.py` | Daily `6M, 1Y, 2Y, 3Y, 5Y, 7Y, 10Y, 15Y, 20Y, 25Y, 30Y` (`R005X`, `R01XX`–`R30XX`); history from **1997** (ingested from `2001-01-02`) | None |
| **France (FR)** | Banque de France Webstat (`FM` OAT TEC) | `backend/app/sources/banquedefrance.py` | Daily `1Y, 2Y, 3Y, 5Y, 7Y, 10Y, 15Y, 20Y, 25Y, 30Y` via public Webstat Open Data CSV (`webstat-fm-1` on `data.gouv.fr`); `1Y–20Y` from `2004-11-03`, `25Y–30Y` from `2006-10`, `10Y` from `2001-01-31` via ECB | None (optional `WEBSTAT_API_KEY` uses batched v2.1 API) |
| **Spain (ES)** | Banco de España (`ti_1_3.csv` + `be2207.csv`) | `backend/app/sources/bde.py` | Daily `6M, 1Y, 2Y, 3Y, 5Y, 10Y, 15Y` (`ti_1_3.csv`, from **1987–1993**, ingested from `2001-01-02`) + monthly `30Y` (`be2207.csv` / `BE_22_7.14`, from `2019-01`) | None |
| **Italy (IT)** | Banca d'Italia (`BMK0200` + `BOT0100`) | `backend/app/sources/bancaditalia.py` | Daily `3Y, 5Y, 10Y, 30Y` BTP (`BMK0200`, from **1988–1993**) + fortnightly `6M, 1Y` BOT (`BOT0100`, from **1984–1988**); ingested from `2001-01-02` (2Y interpolated between 1Y and 3Y in Compare) | None |
| **Greece (GR)** | Bank of Greece (HDAT) | Planned (currently ECB `10Y`) | Monthly `10Y` from `2001-01-31` via ECB `IRS` | None |
| **Belgium (BE)** | Belgian Debt Agency / NBB | Planned (currently ECB `10Y`) | Monthly `10Y` from `2001-01-31` via ECB `IRS` | None |
| **Austria (AT)** | OeNB (`isawebstat`) | Planned (currently ECB `10Y`) | Monthly `10Y` from `2001-01-31` via ECB `IRS` | None |
| **Netherlands (NL)** | DSTA / DNB | Planned (currently ECB `10Y`) | Monthly `10Y` from `2001-01-31` via ECB `IRS` | None |

### ECB Data Portal (10Y baseline & cross-check)

- Base: `https://data-api.ecb.europa.eu/service/data/IRS`
- Batched SDMX query:
  `IRS/M.IT+DE+FR+ES+GR+BE+AT+NL.L.L40.CI.0000.EUR.N.Z?format=csvdata&startPeriod=YYYY-MM`
- Publishes monthly (`M`) `YYYY-MM` periods (mapped to month-end dates) back to before 2001 for all 8 countries.
- Adapter: `backend/app/sources/ecb.py`. National daily feeds override ECB on exact `(country_code, curve_date, tenor_months)` overlap.

### Running official ingestion & historical backfill

```bash
# Full Euro-era backfill from 2001-01-01 (~45s, idempotent)
make backfill
# or:
cd backend && .venv/bin/python -m app.jobs.daily --source official --since 2001-01-01

# Daily incremental refresh (trailing 15 months)
make official
# or:
cd backend && .venv/bin/python -m app.jobs.daily --source official
```

Set `DATA_SOURCE=official` in `.env` to serve the official institutional curves and benchmark ladder across the entire Mini App.

### Note on 50Y maturities and individual ISINs

- The API and UI support maturities from **6M to 50Y** (`6–600` months), while official central-bank constant-maturity feeds currently top out at **30Y**.
- Official benchmark bonds are stored under synthetic constant-maturity identifiers (`OFF{CC}{MMM}M`, e.g., `OFFDE006M`, `OFFIT120M`, `OFFES360M`) with approximate clean prices computed at constant residual maturity (`tenor_months / 12.0`).

## Normalization & validation rules

- All yields stored as percentages (e.g. `3.456` = 3.456%), validated in `[-5.0%, 25.0%]` (negative Euro-area yields during 2015–2021 are valid).
- Clean prices stored as percent of par.
- Dates are ISO `YYYY-MM-DD`, market close in CET.
- One quote per `(bond_id, quote_date)` and one curve point per `(country_code, curve_date, tenor_months, source)`.
- Missing non-trading dates are forward-filled at query time within a 90-day lookback window so fortnightly/monthly tenors stay visible without leaking discontinued series across years.
- A maturity or country that did not exist at a historical snapshot date returns `null` / `—`, never a fabricated value.
- Curve monotonicity is not required (curve inversions are valid).
- Every ingestion run is logged in `ingestion_runs` with row count, timestamps, and any partial warnings/errors.
