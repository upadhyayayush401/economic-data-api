"""FastAPI application: JSON API under /api, chart page at /."""

import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from app import crud, models, schemas
from app.config import settings
from app.database import Base, engine, get_db

STATIC_DIR = Path(__file__).parent / "static"
DEFAULT_INDICATOR = "FP.CPI.TOTL.ZG"  # Inflation, consumer prices (annual %)
MAX_COMPARE = 8

DbSession = Annotated[Session, Depends(get_db)]


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)  # creates the tables on first start
    yield


app = FastAPI(
    title="Economic Data API",
    description=(
        "Inflation, GDP growth and unemployment by country and year "
        "(source: World Bank), stored in MySQL and served as JSON."
    ),
    version="1.0.0",
    lifespan=lifespan,
)
router = APIRouter(prefix="/api")


# ---------- helpers ----------


def require_api_key(x_api_key: Annotated[str | None, Header()] = None) -> None:
    """Protects the write endpoints. Reads are public."""
    if not x_api_key or not secrets.compare_digest(
        x_api_key.encode(), settings.api_key.encode()
    ):
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key header")


def _country_or_404(db: Session, code: str) -> models.Country:
    country = crud.get_country(db, code)
    if country is None:
        raise HTTPException(status_code=404, detail=f"Unknown country code: {code.upper()}")
    return country


def _indicator_or_404(db: Session, code: str) -> models.Indicator:
    indicator = crud.get_indicator(db, code)
    if indicator is None:
        raise HTTPException(status_code=404, detail=f"Unknown indicator code: {code}")
    return indicator


def _check_years(start_year: int | None, end_year: int | None) -> None:
    if start_year is not None and end_year is not None and start_year > end_year:
        raise HTTPException(status_code=422, detail="start_year must not be after end_year")


StartYear = Annotated[int | None, Query(ge=1900, le=2100)]
EndYear = Annotated[int | None, Query(ge=1900, le=2100)]


# ---------- read endpoints ----------


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/countries", response_model=list[schemas.CountryOut])
def list_countries(db: DbSession):
    return crud.list_countries(db)


@router.get("/indicators", response_model=list[schemas.IndicatorOut])
def list_indicators(db: DbSession):
    return crud.list_indicators(db)


@router.get("/observations", response_model=list[schemas.ObservationOut])
def list_observations(
    db: DbSession,
    country: str | None = None,
    indicator: str | None = None,
    start_year: StartYear = None,
    end_year: EndYear = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    """Raw rows, filterable and paginated."""
    _check_years(start_year, end_year)
    return crud.list_observations(db, country, indicator, start_year, end_year, limit, offset)


@router.get("/series", response_model=schemas.SeriesOut)
def get_series(
    db: DbSession,
    country: str,
    indicator: str = DEFAULT_INDICATOR,
    start_year: StartYear = None,
    end_year: EndYear = None,
):
    """One country's yearly values for one indicator."""
    _check_years(start_year, end_year)
    country_obj = _country_or_404(db, country)
    indicator_obj = _indicator_or_404(db, indicator)
    points = crud.get_series(db, country_obj.code, indicator_obj.code, start_year, end_year)
    return schemas.SeriesOut(
        country=schemas.CountryOut.model_validate(country_obj),
        indicator=schemas.IndicatorOut.model_validate(indicator_obj),
        points=[schemas.SeriesPoint(year=y, value=v) for y, v in points],
    )


@router.get("/compare", response_model=schemas.CompareOut)
def compare(
    db: DbSession,
    countries: Annotated[str, Query(description="Comma-separated ISO codes, e.g. IND,USA,CHN")],
    indicator: str = DEFAULT_INDICATOR,
    start_year: StartYear = None,
    end_year: EndYear = None,
):
    """Several countries side by side for one indicator (what the chart page uses)."""
    _check_years(start_year, end_year)
    codes = list(dict.fromkeys(c.strip().upper() for c in countries.split(",") if c.strip()))
    if not codes:
        raise HTTPException(status_code=422, detail="Provide at least one country code")
    if len(codes) > MAX_COMPARE:
        raise HTTPException(status_code=422, detail=f"Compare at most {MAX_COMPARE} countries")
    indicator_obj = _indicator_or_404(db, indicator)
    series: dict[str, list[schemas.SeriesPoint]] = {}
    for code in codes:
        country_obj = _country_or_404(db, code)
        points = crud.get_series(db, country_obj.code, indicator_obj.code, start_year, end_year)
        series[country_obj.code] = [schemas.SeriesPoint(year=y, value=v) for y, v in points]
    return schemas.CompareOut(
        indicator=schemas.IndicatorOut.model_validate(indicator_obj), series=series
    )


@router.get("/summary", response_model=schemas.SummaryOut)
def summary(
    db: DbSession,
    country: str,
    indicator: str = DEFAULT_INDICATOR,
    start_year: StartYear = None,
    end_year: EndYear = None,
):
    """Average, spread, highest/lowest year, latest value and decade averages."""
    _check_years(start_year, end_year)
    country_obj = _country_or_404(db, country)
    indicator_obj = _indicator_or_404(db, indicator)
    result = crud.get_summary(db, country_obj, indicator_obj, start_year, end_year)
    if result is None:
        raise HTTPException(status_code=404, detail="No data for this country, indicator and range")
    return result


# ---------- write endpoints (need X-API-Key) ----------


@router.post(
    "/observations",
    response_model=schemas.ObservationOut,
    status_code=201,
    dependencies=[Depends(require_api_key)],
)
def create_observation(data: schemas.ObservationCreate, db: DbSession):
    _country_or_404(db, data.country_code)
    _indicator_or_404(db, data.indicator_code)
    try:
        return crud.create_observation(db, data)
    except crud.DuplicateObservation:
        raise HTTPException(
            status_code=409,
            detail="An observation for this country, indicator and year already exists",
        )


@router.put(
    "/observations/{observation_id}",
    response_model=schemas.ObservationOut,
    dependencies=[Depends(require_api_key)],
)
def update_observation(observation_id: int, data: schemas.ObservationUpdate, db: DbSession):
    obs = crud.get_observation(db, observation_id)
    if obs is None:
        raise HTTPException(status_code=404, detail="Observation not found")
    return crud.update_observation(db, obs, data.value)


@router.delete(
    "/observations/{observation_id}",
    status_code=204,
    dependencies=[Depends(require_api_key)],
)
def delete_observation(observation_id: int, db: DbSession):
    obs = crud.get_observation(db, observation_id)
    if obs is None:
        raise HTTPException(status_code=404, detail="Observation not found")
    crud.delete_observation(db, obs)
    return Response(status_code=204)


app.include_router(router)


# ---------- chart page ----------


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
