"""Database queries. Kept separate from the routes so they are easy to test."""

import statistics

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models, schemas


class DuplicateObservation(Exception):
    """An observation for this country, indicator and year already exists."""


def list_countries(db: Session) -> list[models.Country]:
    return list(db.scalars(select(models.Country).order_by(models.Country.name)))


def list_indicators(db: Session) -> list[models.Indicator]:
    return list(db.scalars(select(models.Indicator).order_by(models.Indicator.name)))


def get_country(db: Session, code: str) -> models.Country | None:
    return db.get(models.Country, code.upper())


def get_indicator(db: Session, code: str) -> models.Indicator | None:
    return db.get(models.Indicator, code)


def _apply_year_range(stmt, start_year: int | None, end_year: int | None):
    if start_year is not None:
        stmt = stmt.where(models.Observation.year >= start_year)
    if end_year is not None:
        stmt = stmt.where(models.Observation.year <= end_year)
    return stmt


def list_observations(
    db: Session,
    country: str | None = None,
    indicator: str | None = None,
    start_year: int | None = None,
    end_year: int | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[models.Observation]:
    stmt = select(models.Observation)
    if country:
        stmt = stmt.where(models.Observation.country_code == country.upper())
    if indicator:
        stmt = stmt.where(models.Observation.indicator_code == indicator)
    stmt = _apply_year_range(stmt, start_year, end_year)
    stmt = (
        stmt.order_by(
            models.Observation.country_code,
            models.Observation.indicator_code,
            models.Observation.year,
        )
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(stmt))


def get_series(
    db: Session,
    country_code: str,
    indicator_code: str,
    start_year: int | None = None,
    end_year: int | None = None,
) -> list[tuple[int, float]]:
    """All (year, value) pairs for one country and indicator, oldest first."""
    stmt = select(models.Observation.year, models.Observation.value).where(
        models.Observation.country_code == country_code.upper(),
        models.Observation.indicator_code == indicator_code,
    )
    stmt = _apply_year_range(stmt, start_year, end_year).order_by(models.Observation.year)
    return [(year, float(value)) for year, value in db.execute(stmt)]


def get_summary(
    db: Session,
    country: models.Country,
    indicator: models.Indicator,
    start_year: int | None = None,
    end_year: int | None = None,
) -> schemas.SummaryOut | None:
    points = get_series(db, country.code, indicator.code, start_year, end_year)
    if not points:
        return None

    values = [value for _, value in points]
    highest = max(points, key=lambda p: p[1])
    lowest = min(points, key=lambda p: p[1])
    latest = points[-1]

    # Average per decade, computed in SQL: 1994 -> 1990, 2007 -> 2000, ...
    decade = (models.Observation.year - (models.Observation.year % 10)).label("decade")
    stmt = select(
        decade, func.avg(models.Observation.value), func.count(models.Observation.id)
    ).where(
        models.Observation.country_code == country.code,
        models.Observation.indicator_code == indicator.code,
    )
    stmt = _apply_year_range(stmt, start_year, end_year)
    stmt = stmt.group_by(decade).order_by(decade)
    decade_rows = [
        schemas.DecadeAverage(decade=int(d), average=round(float(avg), 2), years=int(n))
        for d, avg, n in db.execute(stmt)
    ]

    return schemas.SummaryOut(
        country=schemas.CountryOut.model_validate(country),
        indicator=schemas.IndicatorOut.model_validate(indicator),
        start_year=points[0][0],
        end_year=points[-1][0],
        count=len(points),
        mean=round(statistics.fmean(values), 2),
        std_dev=round(statistics.stdev(values), 2) if len(values) > 1 else None,
        highest=schemas.YearValue(year=highest[0], value=highest[1]),
        lowest=schemas.YearValue(year=lowest[0], value=lowest[1]),
        latest=schemas.YearValue(year=latest[0], value=latest[1]),
        decade_averages=decade_rows,
    )


def get_observation(db: Session, observation_id: int) -> models.Observation | None:
    return db.get(models.Observation, observation_id)


def create_observation(
    db: Session, data: schemas.ObservationCreate
) -> models.Observation:
    obs = models.Observation(
        country_code=data.country_code.upper(),
        indicator_code=data.indicator_code,
        year=data.year,
        value=data.value,
    )
    db.add(obs)
    try:
        db.commit()
    except IntegrityError as exc:  # unique constraint on (country, indicator, year)
        db.rollback()
        raise DuplicateObservation from exc
    db.refresh(obs)
    return obs


def update_observation(
    db: Session, obs: models.Observation, value: float
) -> models.Observation:
    obs.value = value
    db.commit()
    db.refresh(obs)
    return obs


def delete_observation(db: Session, obs: models.Observation) -> None:
    db.delete(obs)
    db.commit()
