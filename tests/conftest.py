import os

# Must be set before the app is imported: settings are read once at import time.
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["API_KEY"] = "test-key"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app import models  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402

API_KEY_HEADER = {"X-API-Key": "test-key"}
INFLATION = "FP.CPI.TOTL.ZG"


@pytest.fixture()
def db_session():
    """A fresh in-memory SQLite database for every test."""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False)()
    yield session
    session.close()
    engine.dispose()


@pytest.fixture()
def seeded(db_session):
    """Made-up numbers, chosen so the expected statistics are easy to check by hand."""
    db_session.add_all(
        [
            models.Country(code="IND", name="India"),
            models.Country(code="USA", name="United States"),
            models.Indicator(code=INFLATION, name="Inflation, consumer prices (annual %)", unit="% per year"),
        ]
    )
    db_session.flush()
    rows = [("IND", 1999, 3.0), ("IND", 2000, 4.0), ("IND", 2001, 8.0), ("IND", 2010, 12.0),
            ("USA", 2000, 3.4), ("USA", 2001, 2.8)]
    db_session.add_all(
        models.Observation(country_code=c, indicator_code=INFLATION, year=y, value=v) for c, y, v in rows
    )
    db_session.commit()
    return db_session


@pytest.fixture()
def client(seeded):
    def override_get_db():
        yield seeded

    app.dependency_overrides[get_db] = override_get_db
    # No `with` block on purpose: it would run the startup hook against the real engine.
    yield TestClient(app)
    app.dependency_overrides.clear()
