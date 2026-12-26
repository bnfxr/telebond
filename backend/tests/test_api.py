def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_countries(client):
    response = client.get("/api/countries")
    assert response.status_code == 200
    codes = {item["code"] for item in response.json()}
    assert codes == {"IT", "DE", "FR", "ES", "GR", "BE", "AT", "NL"}


def test_ladder(client):
    response = client.get(
        "/api/ladder",
        params={"countries": "IT,DE", "maturity_min": 10, "maturity_max": 310},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["as_of"] == "2026-11-27"
    assert data["count"] > 0
    assert all(row["country_code"] in {"IT", "DE"} for row in data["rows"])
    assert all(10 <= row["tenor_months"] <= 310 for row in data["rows"])
    assert any(row["change_12m_bps"] is not None for row in data["rows"])


def test_ladder_snapshot_1y(client):
    response = client.get("/api/ladder", params={"date": "12m", "countries": "IT"})
    assert response.status_code == 200
    data = response.json()
    assert data["as_of"] is not None
    assert data["as_of"] < "2026-11-27"


def test_bond_detail_and_history(client):
    ladder = client.get("/api/ladder", params={"countries": "IT"}).json()
    isin = ladder["rows"][0]["isin"]

    response = client.get(f"/api/bonds/{isin}", params={"range": "1y"})
    assert response.status_code == 200
    data = response.json()
    assert data["bond"]["isin"] == isin
    assert len(data["stats"]) == 5
    assert data["history"]
    assert data["current_ytm"] is not None

    history = client.get(f"/api/bonds/{isin}/history", params={"range": "3m"})
    assert history.status_code == 200
    assert len(history.json()) > 0


def test_curve(client):
    response = client.get("/api/curve", params={"countries": "IT,DE"})
    assert response.status_code == 200
    data = response.json()
    assert len(data["series"]) == 2
    assert len(data["series"][0]["points"]) == 10


def test_curve_evolution(client):
    response = client.get(
        "/api/curve-evolution",
        params={"country": "IT", "periods": "today,1m,6m,1y"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["country_code"] == "IT"
    assert data["as_of"] == "2026-11-27"
    assert [snap["period"] for snap in data["snapshots"]] == [
        "today",
        "1m",
        "6m",
        "1y",
    ]
    assert len(data["rows"]) == 10
    row_10y = next(r for r in data["rows"] if r["tenor_months"] == 120)
    assert row_10y["current_ytm"] is not None
    assert row_10y["changes_bps"]["1m"] is not None
    assert row_10y["changes_bps"]["1y"] is not None

    missing = client.get("/api/curve-evolution", params={"country": "ZZ"})
    assert missing.status_code == 404


def test_compare(client):
    response = client.get(
        "/api/compare",
        params={"countries": "IT,DE", "tenor": 120, "range": "1y"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["base"] == "DE"
    assert data["tenor_months"] == 120
    assert len(data["rows"]) == 2
    assert data["series"]


def test_spreads(client):
    response = client.get("/api/spreads", params={"base": "DE", "tenor": 120})
    assert response.status_code == 200
    data = response.json()
    assert len(data["rows"]) == 8


def test_search(client):
    response = client.get("/api/search", params={"q": "Italy 3Y"})
    assert response.status_code == 200
    results = response.json()
    assert results
    assert results[0]["country_code"] == "IT"
    assert abs(results[0]["tenor_months"] - 36) <= 6


def test_search_by_isin(client):
    exact = client.get("/api/search", params={"q": "DEMOIT036M"})
    assert exact.status_code == 200
    exact_rows = exact.json()
    assert len(exact_rows) == 1
    assert exact_rows[0]["isin"] == "DEMOIT036M"

    partial = client.get("/api/search", params={"q": "demofr"})
    assert partial.status_code == 200
    partial_rows = partial.json()
    assert len(partial_rows) == 10
    assert all(row["country_code"] == "FR" for row in partial_rows)


def test_search_by_name_and_no_match(client):
    by_name = client.get("/api/search", params={"q": "benchmark"})
    assert by_name.status_code == 200
    assert len(by_name.json()) > 0

    none = client.get("/api/search", params={"q": "ZZZNONEXISTENT999"})
    assert none.status_code == 200
    assert none.json() == []


def test_export_csv(client):
    response = client.get("/api/export.csv", params={"countries": "IT"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "country_code" in response.text
    assert "IT" in response.text


def test_meta(client):
    response = client.get("/api/meta")
    assert response.status_code == 200
    data = response.json()
    assert data["bonds"] > 0
    assert data["quotes"] > 0
    assert data["last_quote_date"] == "2026-11-27"
