"""Get World Bank data into the database.

Two sources:
  * the World Bank API (needs internet access)
  * a CSV downloaded from data.worldbank.org (works offline)

Both produce a list of `Record`s, and `upsert_records` writes them. Running a load
twice never creates duplicates: existing rows are updated, new rows are inserted.
"""

import csv
from dataclasses import dataclass
from pathlib import Path

import requests
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models

WORLD_BANK_URL = "https://api.worldbank.org/v2/country/{countries}/indicator/{indicator}"

# Listed in the order the chart page assigns colours (India first).
DEFAULT_COUNTRIES = {
    "IND": "India",
    "USA": "United States",
    "CHN": "China",
    "GBR": "United Kingdom",
    "JPN": "Japan",
    "BRA": "Brazil",
    "DEU": "Germany",
    "ZAF": "South Africa",
}

DEFAULT_INDICATORS = {
    "FP.CPI.TOTL.ZG": ("Inflation, consumer prices (annual %)", "% per year"),
    "NY.GDP.MKTP.KD.ZG": ("GDP growth (annual %)", "% per year"),
    "SL.UEM.TOTL.ZS": ("Unemployment, total (% of total labor force)", "% of labour force"),
}


@dataclass(frozen=True)
class Record:
    country_code: str
    country_name: str
    indicator_code: str
    indicator_name: str
    year: int
    value: float


# ---------- reading ----------


def parse_worldbank_json(payload: list) -> list[Record]:
    """Turn one page of a World Bank API response into Records.

    The response is [page_info, rows]. Years with no value (null) and regional
    aggregates such as "World" (no ISO3 code) are skipped.
    """
    if len(payload) < 2 or payload[1] is None:
        return []
    records = []
    for row in payload[1]:
        code = row.get("countryiso3code") or ""
        year_text = str(row.get("date", ""))
        if len(code) != 3 or row.get("value") is None or not year_text.isdigit():
            continue
        records.append(
            Record(
                country_code=code,
                country_name=row["country"]["value"],
                indicator_code=row["indicator"]["id"],
                indicator_name=row["indicator"]["value"],
                year=int(year_text),
                value=float(row["value"]),
            )
        )
    return records


def fetch_worldbank(
    countries: list[str], indicator: str, start_year: int, end_year: int, timeout: int = 30
) -> list[Record]:
    """Download one indicator for several countries from the World Bank API."""
    url = WORLD_BANK_URL.format(countries=";".join(countries), indicator=indicator)
    records: list[Record] = []
    page = 1
    while True:
        response = requests.get(
            url,
            params={
                "format": "json",
                "per_page": 1000,
                "page": page,
                "date": f"{start_year}:{end_year}",
            },
            timeout=timeout,
        )
        response.raise_for_status()
        payload = response.json()
        # On errors the API answers with [{"message": [...]}] instead of [info, rows].
        if not isinstance(payload, list) or len(payload) < 2:
            raise RuntimeError(f"Unexpected World Bank response: {str(payload)[:200]}")
        records.extend(parse_worldbank_json(payload))
        if page >= int(payload[0].get("pages", 1)):
            return records
        page += 1


def parse_worldbank_wide_csv(
    path: Path | str,
    countries: list[str],
    start_year: int = 1900,
    end_year: int = 2100,
) -> list[Record]:
    """Read a CSV downloaded from data.worldbank.org (one column per year).

    These files start with a few metadata lines before the real header row, and
    every row ends with a trailing comma - both are handled here.
    """
    with open(path, newline="", encoding="utf-8-sig") as handle:
        lines = handle.read().splitlines()
    header_index = next(
        (i for i, line in enumerate(lines) if line.lstrip('"').startswith("Country Name")),
        None,
    )
    if header_index is None:
        raise ValueError("Could not find the 'Country Name' header row in the CSV")

    wanted = {code.upper() for code in countries}
    records = []
    for row in csv.DictReader(lines[header_index:]):
        code = (row.get("Country Code") or "").upper()
        if code not in wanted:
            continue
        for column, cell in row.items():
            if not column or not column.isdigit() or not cell:
                continue
            year = int(column)
            if start_year <= year <= end_year:
                records.append(
                    Record(
                        country_code=code,
                        country_name=row["Country Name"],
                        indicator_code=row["Indicator Code"],
                        indicator_name=row["Indicator Name"],
                        year=year,
                        value=float(cell),
                    )
                )
    return records


# ---------- writing ----------


def upsert_records(db: Session, records: list[Record]) -> tuple[int, int]:
    """Insert new observations and update changed ones. Returns (inserted, updated)."""
    if not records:
        return 0, 0

    countries = {c.code: c for c in db.scalars(select(models.Country))}
    indicators = {i.code: i for i in db.scalars(select(models.Indicator))}
    for rec in records:
        if rec.country_code not in countries:
            countries[rec.country_code] = models.Country(
                code=rec.country_code, name=rec.country_name
            )
            db.add(countries[rec.country_code])
        if rec.indicator_code not in indicators:
            unit = DEFAULT_INDICATORS.get(rec.indicator_code, ("", ""))[1]
            indicators[rec.indicator_code] = models.Indicator(
                code=rec.indicator_code, name=rec.indicator_name, unit=unit
            )
            db.add(indicators[rec.indicator_code])
    db.flush()  # parents must exist before the observations that reference them

    existing = {
        (o.country_code, o.indicator_code, o.year): o
        for o in db.scalars(
            select(models.Observation).where(
                models.Observation.country_code.in_({r.country_code for r in records}),
                models.Observation.indicator_code.in_({r.indicator_code for r in records}),
            )
        )
    }

    inserted = updated = 0
    for rec in records:
        key = (rec.country_code, rec.indicator_code, rec.year)
        current = existing.get(key)
        if current is None:
            obs = models.Observation(
                country_code=rec.country_code,
                indicator_code=rec.indicator_code,
                year=rec.year,
                value=rec.value,
            )
            db.add(obs)
            existing[key] = obs
            inserted += 1
        elif abs(float(current.value) - rec.value) > 1e-9:
            current.value = rec.value
            updated += 1
    db.commit()
    return inserted, updated
