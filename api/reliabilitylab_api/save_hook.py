"""Optional persistence hook used by ``rlab run --save``.

The core package never imports this module: the CLI looks the hook up through the
``reliabilitylab.savers`` entry point (or, when the API is installed but not
registered, by importing this module by name at runtime). Keeping it here means
the layering rule "core must not import the persistence API" stays intact.
"""

from __future__ import annotations

from reliabilitylab.experiment import ExperimentResult
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from reliabilitylab_api.config import Settings
from reliabilitylab_api.repository import import_datasets, save_experiment


def save_run(result: ExperimentResult) -> int:
    """Import the registry if needed and persist one experiment; return its ID."""
    engine = create_engine(Settings().database_url)
    try:
        with Session(engine) as session, session.begin():
            import_datasets(session)
            return save_experiment(session, result)
    finally:
        engine.dispose()
