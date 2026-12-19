# Economic Data API

A REST API and chart page for country-level economic data: **inflation, GDP growth and unemployment** for India and seven other economies, from the World Bank.

Data is loaded from the World Bank into **MySQL**, served as JSON by a **FastAPI** backend, and explored in the browser through an **HTML + Chart.js** page.

```
World Bank API / CSV ──► scripts/load_data.py ──► MySQL ──► FastAPI (/api/...) ──► HTML chart page (/)
```

## Features

- Loader that pulls data from the World Bank API or from a downloaded CSV, and is safe to re-run (it updates existing rows instead of duplicating them)
- Read endpoints for countries, indicators, raw rows (with filters and pagination), yearly series, multi-country comparison, and summary statistics
- Summary statistics: average, standard deviation, highest, lowest and latest year, and decade averages (computed in SQL)
- Write endpoints (create, update, delete) protected by an API key
- Input validation, proper status codes (401, 404, 409, 422) and automatic interactive docs at `/docs`
- Chart page with indicator and year filters, up to 5 countries at once, a summary table, a data table, and light and dark mode
- Seven SQL analysis queries using joins, window functions (`LAG`, `RANK`, `ROW_NUMBER`, moving averages) and aggregation
- 28 automated tests

## Tech stack

Python, FastAPI, SQLAlchemy 2, MySQL 8, Pydantic, HTML/CSS/JavaScript, Chart.js, pytest.

## Project structure

```
economic-data-api/
├── app/
│   ├── main.py          # routes, API-key check, serves the chart page
│   ├── crud.py          # database queries
│   ├── models.py        # tables: countries, indicators, observations
│   ├── schemas.py       # request and response models
│   ├── etl.py           # World Bank API and CSV parsing, upsert logic
│   ├── database.py      # engine and session
│   ├── config.py        # settings from environment / .env
│   └── static/index.html
├── scripts/load_data.py # command-line data loader
├── sql/
│   ├── schema.sql           # table definitions (optional, the app creates them)
│   └── analysis_queries.sql # 7 analysis queries
├── tests/
├── docker-compose.yml   # MySQL for local development
├── requirements.txt
└── .env.example
```

## Database design

```
countries (code PK, name)        indicators (code PK, name, unit)
          \                              /
           observations (id PK, country_code FK, indicator_code FK, year, value)
           UNIQUE (country_code, indicator_code, year)
```

One row in `observations` is one number: a country's value for an indicator in a year. The unique key stops duplicates, and the index on `(indicator_code, year)` speeds up the chart queries.

## Setup

You need Python 3.10 or newer and a MySQL 8 database. The easiest way to get MySQL is Docker.

**1. Install the dependencies**

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
```

**2. Start MySQL**

```bash
docker compose up -d
```

(Already have MySQL installed? Create a database with `CREATE DATABASE economic_data;` and skip this step.)

**3. Configure**

```bash
cp .env.example .env             # Windows: copy .env.example .env
```

Open `.env` and set `DATABASE_URL` to match your MySQL user and password, and set `API_KEY` to your own secret.

**4. Load the data**

```bash
python scripts/load_data.py
```

This downloads 1990 to the current year for 8 countries and 3 indicators. If your network blocks the World Bank API, download the CSV files instead from `data.worldbank.org` (search for the indicator, click **Download**, choose **CSV**; it arrives as a zip, so unzip it) and load the main data file:

```bash
python scripts/load_data.py --csv API_FP.CPI.TOTL.ZG_DS2_en_csv_v2_*.csv
```

Useful options: `--countries IND USA`, `--indicators FP.CPI.TOTL.ZG`, `--start-year 2000`.

**5. Run**

```bash
uvicorn app.main:app --reload
```

- Chart page: http://127.0.0.1:8000
- Interactive API docs: http://127.0.0.1:8000/docs

**6. Test**

```bash
pytest
```

The tests use an in-memory SQLite database, so they need no MySQL.

## API reference

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/health` | Health check |
| GET | `/api/countries` | All countries |
| GET | `/api/indicators` | All indicators |
| GET | `/api/observations` | Raw rows. Filters: `country`, `indicator`, `start_year`, `end_year`, `limit`, `offset` |
| GET | `/api/series` | One country's yearly values. Params: `country`, `indicator`, `start_year`, `end_year` |
| GET | `/api/compare` | Several countries side by side. Params: `countries` (e.g. `IND,USA`), `indicator`, years |
| GET | `/api/summary` | Mean, std. dev., highest, lowest, latest and decade averages |
| POST | `/api/observations` | Add a row (needs `X-API-Key`) |
| PUT | `/api/observations/{id}` | Change a value (needs `X-API-Key`) |
| DELETE | `/api/observations/{id}` | Delete a row (needs `X-API-Key`) |

The default indicator is `FP.CPI.TOTL.ZG` (inflation). The other codes are `NY.GDP.MKTP.KD.ZG` (GDP growth) and `SL.UEM.TOTL.ZS` (unemployment).

**Examples**

```bash
# India's inflation since 2015
curl "http://127.0.0.1:8000/api/series?country=IND&start_year=2015"

# India vs the US
curl "http://127.0.0.1:8000/api/compare?countries=IND,USA&start_year=2000"

# Summary statistics for India
curl "http://127.0.0.1:8000/api/summary?country=IND"

# Add a data point
curl -X POST http://127.0.0.1:8000/api/observations \
  -H "Content-Type: application/json" -H "X-API-Key: your-key" \
  -d '{"country_code":"IND","indicator_code":"FP.CPI.TOTL.ZG","year":2030,"value":4.5}'
```

## SQL analysis

`sql/analysis_queries.sql` answers questions such as:

- Which decade had the highest average inflation in each country?
- How much did India's inflation change from one year to the next? (`LAG`)
- What is the 5-year moving average of inflation? (window frame)
- Which countries have had the highest inflation since 2000? (`RANK`)
- In which years was inflation high while growth was weak? (self-join)

## Design decisions

- **SQLAlchemy ORM with a separate `crud.py`**: routes stay short, and the queries can be tested without HTTP.
- **Upsert loader**: re-running the loader is safe, and revised World Bank figures update existing rows.
- **API key on writes only**: the data is public, but only the owner should change it.
- **Each country keeps one colour on the chart**, whichever others are selected, and the chart is capped at 5 lines so it stays readable.

## Ideas to extend it

- Add more indicators (interest rates, exchange rates, trade) and more countries
- Cache popular endpoints, or add response caching headers
- A scheduled job (cron) that refreshes the data every month
- Deploy it (Render, Railway or a VPS) with a hosted MySQL database
- Add a correlation endpoint between two indicators

## Data source

[World Bank Open Data](https://data.worldbank.org), licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
