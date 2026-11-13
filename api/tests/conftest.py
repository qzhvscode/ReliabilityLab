"""Shared SQLite fixtures for the REST contract tests."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from alembic import command
from reliabilitylab_api.main import create_app
from reliabilitylab_api.repository import import_datasets

API_ROOT = Path(__file__).resolve().parents[1]


def migrate(connection, direction: str = "up") -> None:
    """Apply or roll back the initial Alembic revision on the supplied connection."""
    config = Config(str(API_ROOT / "alembic.ini"))
    config.attributes["connection"] = connection
    action = command.upgrade if direction == "up" else command.downgrade
    action(config, "head" if direction == "up" else "base")


@pytest.fixture()
def engine() -> Iterator[Engine]:
    """One isolated in-memory database shared by the app and its requests."""
    database = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    with database.begin() as connection:
        migrate(connection)
    try:
        yield database
    finally:
        database.dispose()


@pytest.fixture()
def client(engine: Engine) -> Iterator[TestClient]:
    """Client without imported datasets."""
    with TestClient(create_app(engine)) as test_client:
        yield test_client


@pytest.fixture()
def client_with_data(engine: Engine) -> Iterator[TestClient]:
    """Client whose database already contains the registry datasets."""
    with Session(engine) as session, session.begin():
        import_datasets(session)
    with TestClient(create_app(engine)) as test_client:
        yield test_client
