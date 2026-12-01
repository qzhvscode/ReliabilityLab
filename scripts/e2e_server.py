"""Serve the API on a fresh temporary SQLite database for the end-to-end tests."""

import os
import tempfile
from pathlib import Path

import uvicorn
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from alembic import command

ROOT = Path(__file__).resolve().parents[1]

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
    # Never the configured database: the tests upload data and run experiments.
    os.environ["DEEPSEEK_API_KEY"] = ""
    os.environ["DATABASE_URL"] = f"sqlite:///{(Path(folder) / 'e2e.db').as_posix()}"
    os.environ["RLAB_SURVEY_DIR"] = str(Path(folder) / "survey")
    from reliabilitylab_api.main import create_app
    from reliabilitylab_api.repository import import_datasets

    engine = create_engine(os.environ["DATABASE_URL"])
    with engine.begin() as connection:
        config = Config(str(ROOT / "api" / "alembic.ini"))
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    with Session(engine) as session, session.begin():
        import_datasets(session)
    uvicorn.run(create_app(engine), host="127.0.0.1", port=8000, log_level="warning")
    engine.dispose()
