"""Database settings loaded from the environment and optional .env file."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Database URL is supplied by the environment, never committed credentials."""

    database_url: str
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )


class SurveySettings(BaseSettings):
    """Location of the CLI-generated survey CSV, independent of the database."""

    rlab_survey_dir: Path = Path(__file__).resolve().parents[2] / "reports" / "survey"
    model_config = Settings.model_config
