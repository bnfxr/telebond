import json

from app.jobs.export_static import export_static


def test_export_static_writes_compact_dataset(session, tmp_path):
    stats = export_static(session, tmp_path)
    assert stats["files"] == 11  # meta, countries, bonds + 8 countries
    assert stats["bonds"] == 80
    assert stats["bytes"] > 0

    meta = json.loads((tmp_path / "meta.json").read_text(encoding="utf-8"))
    assert meta["data_source"] == "fixtures"
    assert meta["first_quote_date"] is not None
    assert meta["last_quote_date"] == "2026-11-27"
    assert meta["bonds"] == 80

    countries = json.loads((tmp_path / "countries.json").read_text(encoding="utf-8"))
    assert len(countries) == 8

    bonds = json.loads((tmp_path / "bonds.json").read_text(encoding="utf-8"))
    assert len(bonds) == 80
    assert all("isin" in b and "tenor_months" in b for b in bonds)

    it = json.loads((tmp_path / "history" / "IT.json").read_text(encoding="utf-8"))
    assert it["country_code"] == "IT"
    assert it["dates"]
    assert "120" in it["tenors"]
    indices, values = it["tenors"]["120"]
    assert len(indices) == len(values) > 100
    assert it["dates"][indices[-1]] == "2026-11-27"
