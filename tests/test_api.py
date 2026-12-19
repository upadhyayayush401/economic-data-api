from tests.conftest import API_KEY_HEADER, INFLATION


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_countries_sorted_by_name(client):
    data = client.get("/api/countries").json()
    assert [c["code"] for c in data] == ["IND", "USA"]


def test_indicators(client):
    data = client.get("/api/indicators").json()
    assert data[0]["code"] == INFLATION
    assert data[0]["unit"] == "% per year"


def test_series_is_ordered_by_year(client):
    data = client.get("/api/series", params={"country": "ind"}).json()  # lower case is accepted
    assert data["country"]["name"] == "India"
    assert [p["year"] for p in data["points"]] == [1999, 2000, 2001, 2010]


def test_series_year_filter(client):
    data = client.get("/api/series", params={"country": "IND", "start_year": 2000, "end_year": 2001}).json()
    assert [p["year"] for p in data["points"]] == [2000, 2001]


def test_series_rejects_reversed_range(client):
    response = client.get("/api/series", params={"country": "IND", "start_year": 2010, "end_year": 2000})
    assert response.status_code == 422


def test_series_unknown_country_is_404(client):
    assert client.get("/api/series", params={"country": "XXX"}).status_code == 404


def test_series_unknown_indicator_is_404(client):
    response = client.get("/api/series", params={"country": "IND", "indicator": "NOPE"})
    assert response.status_code == 404


def test_compare_returns_each_country(client):
    data = client.get("/api/compare", params={"countries": "IND,USA"}).json()
    assert set(data["series"]) == {"IND", "USA"}
    assert len(data["series"]["USA"]) == 2


def test_compare_ignores_duplicates_and_spaces(client):
    data = client.get("/api/compare", params={"countries": "IND, ind ,IND"}).json()
    assert list(data["series"]) == ["IND"]


def test_compare_needs_a_country(client):
    assert client.get("/api/compare", params={"countries": " , "}).status_code == 422


def test_summary_statistics(client):
    data = client.get("/api/summary", params={"country": "IND"}).json()
    assert data["count"] == 4
    assert data["mean"] == 6.75  # (3 + 4 + 8 + 12) / 4
    assert data["std_dev"] == 4.11
    assert data["highest"] == {"year": 2010, "value": 12.0}
    assert data["lowest"] == {"year": 1999, "value": 3.0}
    assert data["latest"] == {"year": 2010, "value": 12.0}
    assert data["start_year"] == 1999 and data["end_year"] == 2010


def test_summary_decade_averages(client):
    decades = client.get("/api/summary", params={"country": "IND"}).json()["decade_averages"]
    assert decades == [
        {"decade": 1990, "average": 3.0, "years": 1},
        {"decade": 2000, "average": 6.0, "years": 2},
        {"decade": 2010, "average": 12.0, "years": 1},
    ]


def test_summary_with_no_data_in_range_is_404(client):
    response = client.get("/api/summary", params={"country": "IND", "start_year": 2020})
    assert response.status_code == 404


def test_observations_pagination(client):
    page = client.get("/api/observations", params={"country": "IND", "limit": 2, "offset": 1}).json()
    assert [row["year"] for row in page] == [2000, 2001]


def test_write_endpoints_need_api_key(client):
    body = {"country_code": "IND", "indicator_code": INFLATION, "year": 2020, "value": 6.2}
    assert client.post("/api/observations", json=body).status_code == 401
    wrong = client.post("/api/observations", json=body, headers={"X-API-Key": "nope"})
    assert wrong.status_code == 401
    assert client.delete("/api/observations/1").status_code == 401


def test_create_update_delete_cycle(client):
    body = {"country_code": "ind", "indicator_code": INFLATION, "year": 2020, "value": 6.2}
    created = client.post("/api/observations", json=body, headers=API_KEY_HEADER)
    assert created.status_code == 201
    obs = created.json()
    assert obs["country_code"] == "IND" and obs["value"] == 6.2

    updated = client.put(f"/api/observations/{obs['id']}", json={"value": 6.5}, headers=API_KEY_HEADER)
    assert updated.status_code == 200 and updated.json()["value"] == 6.5

    assert client.delete(f"/api/observations/{obs['id']}", headers=API_KEY_HEADER).status_code == 204
    years = [p["year"] for p in client.get("/api/series", params={"country": "IND"}).json()["points"]]
    assert 2020 not in years


def test_create_duplicate_is_409(client):
    body = {"country_code": "IND", "indicator_code": INFLATION, "year": 2000, "value": 1.0}
    assert client.post("/api/observations", json=body, headers=API_KEY_HEADER).status_code == 409


def test_create_unknown_country_is_404(client):
    body = {"country_code": "XXX", "indicator_code": INFLATION, "year": 2020, "value": 1.0}
    assert client.post("/api/observations", json=body, headers=API_KEY_HEADER).status_code == 404


def test_create_validates_input(client):
    body = {"country_code": "IND", "indicator_code": INFLATION, "year": 1800, "value": 1.0}
    assert client.post("/api/observations", json=body, headers=API_KEY_HEADER).status_code == 422


def test_update_and_delete_missing_row_is_404(client):
    assert client.put("/api/observations/9999", json={"value": 1}, headers=API_KEY_HEADER).status_code == 404
    assert client.delete("/api/observations/9999", headers=API_KEY_HEADER).status_code == 404


def test_chart_page_is_served(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Economic Data Explorer" in response.text
