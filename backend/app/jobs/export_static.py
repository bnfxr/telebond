"""Export TeleBond database to compact static JSON files for static frontend builds.

Writes a self-contained static dataset into an output directory (typically
`frontend/public/data`):
  - `meta.json`       — dataset summary & history bounds (`MetaResponse`)
  - `countries.json`  — country catalog (`CountryOut[]`)
  - `bonds.json`      — active benchmark bonds (`BondInfo[]`)
  - `history/{CC}.json` — compact date-indexed curve history per country:
        {
          "country_code": "DE",
          "country_name": "Germany",
          "dates": ["2001-01-02", ...],
          "tenors": {
            "6":   [[0, 1, ...], [4.55, 4.52, ...]],
            "120": [[0, 1, ...], [4.80, 4.78, ...]]
          }
        }

Usage:
    python -m app.jobs.export_static --out ../frontend/public/data
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import SessionLocal, init_db
from ..models import Bond, BondQuote, Country, CurvePoint
from ..services import queries


def _write_json(path: Path, payload: object) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
    path.write_text(text, encoding="utf-8")
    return len(text.encode("utf-8"))


def export_static(db: Session, out_dir: Path) -> dict[str, int]:
    """Export active dataset from `db` to compact static JSON files in `out_dir`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    history_dir = out_dir / "history"
    history_dir.mkdir(parents=True, exist_ok=True)

    meta = queries.get_meta(db)
    countries = queries.get_countries(db)
    curve_source = queries._active_curve_source(db)
    quote_source = queries._active_quote_source(db)
    as_of = queries.latest_quote_date(db) or queries.latest_curve_date(db)

    total_bytes = 0
    total_bytes += _write_json(out_dir / "meta.json", meta.model_dump(mode="json"))
    total_bytes += _write_json(
        out_dir / "countries.json",
        [
            {"code": c.code, "name": c.name, "currency": c.currency}
            for c in countries
        ],
    )

    # Export active benchmark bonds matching the active quote source
    bond_stmt = (
        select(Bond, Country)
        .join(Country, Bond.country_code == Country.code)
        .order_by(Bond.country_code, Bond.maturity_date, Bond.isin)
    )
    if quote_source is not None:
        active_bond_ids = (
            select(BondQuote.bond_id)
            .where(BondQuote.source == quote_source)
            .distinct()
        )
        bond_stmt = bond_stmt.where(Bond.id.in_(active_bond_ids))

    bonds_payload: list[dict] = []
    for bond, country in db.execute(bond_stmt).all():
        tenor = (
            queries._effective_tenor_months(bond, as_of)
            if as_of is not None
            else 0
        )
        bonds_payload.append(
            {
                "isin": bond.isin,
                "name": bond.name,
                "country_code": bond.country_code,
                "country_name": country.name,
                "coupon": bond.coupon,
                "maturity_date": bond.maturity_date.isoformat(),
                "tenor_months": tenor,
            }
        )
    bonds_payload.sort(key=lambda item: (item["country_code"], item["tenor_months"], item["isin"]))
    total_bytes += _write_json(out_dir / "bonds.json", bonds_payload)

    # Export per-country compact curve history
    country_names = {c.code: c.name for c in countries}
    points_by_country: dict[str, list[tuple[str, int, float]]] = defaultdict(list)
    if curve_source is not None:
        rows = db.execute(
            select(
                CurvePoint.country_code,
                CurvePoint.curve_date,
                CurvePoint.tenor_months,
                CurvePoint.ytm,
            )
            .where(CurvePoint.source == curve_source)
            .order_by(
                CurvePoint.country_code.asc(),
                CurvePoint.curve_date.asc(),
                CurvePoint.tenor_months.asc(),
            )
        ).all()
        for cc, curve_date, tenor_months, ytm in rows:
            points_by_country[cc].append(
                (curve_date.isoformat(), tenor_months, round(ytm, 6))
            )

    files_written = 3
    for country in countries:
        pts = points_by_country.get(country.code, [])
        unique_dates = sorted({d for d, _, _ in pts})
        date_to_idx = {d: idx for idx, d in enumerate(unique_dates)}

        tenor_indices: dict[int, list[int]] = defaultdict(list)
        tenor_values: dict[int, list[float]] = defaultdict(list)
        for d, tenor, ytm in pts:
            tenor_indices[tenor].append(date_to_idx[d])
            tenor_values[tenor].append(ytm)

        tenors_payload = {
            str(tenor): [tenor_indices[tenor], tenor_values[tenor]]
            for tenor in sorted(tenor_indices)
        }
        payload = {
            "country_code": country.code,
            "country_name": country_names.get(country.code, country.code),
            "dates": unique_dates,
            "tenors": tenors_payload,
        }
        total_bytes += _write_json(history_dir / f"{country.code}.json", payload)
        files_written += 1

    return {
        "files": files_written,
        "bonds": len(bonds_payload),
        "bytes": total_bytes,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Export TeleBond database to static JSON files"
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("../frontend/public/data"),
        help="output directory for static JSON files",
    )
    args = parser.parse_args()
    init_db()
    with SessionLocal() as db:
        stats = export_static(db, args.out)
    kb = stats["bytes"] / 1024.0
    print(
        f"static export complete: {stats['files']} files, "
        f"{stats['bonds']} bonds, {kb:.1f} KB -> {args.out}"
    )


if __name__ == "__main__":
    main()
