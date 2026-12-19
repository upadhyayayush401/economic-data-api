"""Application settings, read from environment variables or a .env file."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # SQLAlchemy URL. MySQL by default; SQLite works too (e.g. sqlite:///./demo.db).
    database_url: str = "mysql+pymysql://root:password@localhost:3306/economic_data"
    # Required in the X-API-Key header for write endpoints (POST / PUT / DELETE).
    api_key: str = "change-me"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
