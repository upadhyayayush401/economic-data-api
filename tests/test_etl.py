from sqlalchemy import func, select

from app import etl, models

INFLATION = "FP.CPI.TOTL.ZG"


def _row(date, value, iso3="IND", country="India"):
    """One row shaped like the World Bank API's JSON (numbers are made up)."""
    return {
        "indicator": {"id": INFLATION, "value": "Inflation, consumer prices (annual %)"},
        "country": {"id": "IN", "value": country},
        "countryiso3code": iso3,
        "date": date,
        "value": value,
    }


PAYLOAD = [
    {"page": 1, "pages": 1, "per_page": 1000, "total": 4},
    [
        _row("2021", 5.1),
        _row("2020", None),                              # no value published yet
        _row("2019", 3.7, iso3="", country="World"),     # regional aggregate, no ISO3 code
        _row("2018", 3.4),
    ],
]


def test_parse_skips_missing_values_and_aggregates():
    records = etl.parse_worldbank_json(PAYLOAD)
    assert [(r.country_code, r.year, r.value) for r in records] == [("IND", 2021, 5.1), ("IND", 2018, 3.4)]


def test_parse_handles_empty_page():
    assert etl.parse_worldbank_json([{"page": 1}, None]) == []


def test_upsert_inserts_creates_parents_and_is_idempotent(db_session):
    records = etl.parse_worldbank_json(PAYLOAD)
    assert etl.upsert_records(db_session, records) == (2, 0)
    assert etl.upsert_records(db_session, records) == (0, 0)  # running again changes nothing

    count = db_session.scalar(select(func.count()).select_from(models.Observation))
    assert count == 2
    assert db_session.get(models.Country, "IND").name == "India"
    assert db_session.get(models.Indicator, INFLATION).unit == "% per year"


def test_upsert_updates_changed_values(db_session):
    etl.upsert_records(db_session, etl.parse_worldbank_json(PAYLOAD))
    revised = [_row("2021", 5.4), _row("2018", 3.4)]
    inserted, updated = etl.upsert_records(db_session, etl.parse_worldbank_json([PAYLOAD[0], revised]))
    assert (inserted, updated) == (0, 1)
    value = db_session.scalar(select(models.Observation.value).where(models.Observation.year == 2021))
    assert value == 5.4


WIDE_CSV = '''"Data Source","World Development Indicators",

"Last Updated Date","2025-01-01",

"Country Name","Country Code","Indicator Name","Indicator Code","1990","1991","2020",
"India","IND","Inflation, consumer prices (annual %)","FP.CPI.TOTL.ZG","9.0","","6.2",
"World","WLD","Inflation, consumer prices (annual %)","FP.CPI.TOTL.ZG","5.0","5.5","3.0",
"United States","USA","Inflation, consumer prices (annual %)","FP.CPI.TOTL.ZG","5.4","4.2","1.2",
'''


def test_parse_wide_csv(tmp_path):
    path = tmp_path / "API_FP.CPI.TOTL.ZG.csv"
    path.write_text(WIDE_CSV, encoding="utf-8")
    records = etl.parse_worldbank_wide_csv(path, countries=["IND", "USA"])
    found = {(r.country_code, r.year, r.value) for r in records}
    assert found == {("IND", 1990, 9.0), ("IND", 2020, 6.2), ("USA", 1990, 5.4), ("USA", 1991, 4.2), ("USA", 2020, 1.2)}


def test_parse_wide_csv_year_range(tmp_path):
    path = tmp_path / "data.csv"
    path.write_text(WIDE_CSV, encoding="utf-8")
    records = etl.parse_worldbank_wide_csv(path, countries=["USA"], start_year=1991, end_year=2000)
    assert [(r.year, r.value) for r in records] == [(1991, 4.2)]
