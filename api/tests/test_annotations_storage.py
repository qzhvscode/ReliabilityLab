"""Notes survive commits and stay scoped to their chart and object."""

import os

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from conftest import API_ROOT
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session

from alembic import command
from reliabilitylab_api.annotations import (
    ChartTarget,
    add_annotation,
    delete_annotation,
    list_annotations,
    update_annotation,
)


@pytest.mark.parametrize(
    "backend",
    ["sqlite", pytest.param("mysql", marks=pytest.mark.slow)],
)
def test_annotations_migration_and_roundtrip(backend):
    url = "sqlite://" if backend == "sqlite" else os.environ.get("RLAB_MYSQL_URL")
    if url is None:
        pytest.skip("RLAB_MYSQL_URL not configured")
    engine = create_engine(url)
    try:
        assert set(inspect(engine).get_table_names()) <= {"alembic_version"}
        try:
            _exercise_migration(engine)
        finally:
            with engine.begin() as connection:
                command.downgrade(_config(connection), "base")
        assert set(inspect(engine).get_table_names()) <= {"alembic_version"}
    finally:
        engine.dispose()


def _config(connection):
    config = Config(str(API_ROOT / "alembic.ini"))
    config.attributes["connection"] = connection
    return config


def _exercise_migration(engine):
    with engine.begin() as connection:
        config = _config(connection)
        parent = (
            ScriptDirectory.from_config(config)
            .get_revision("0005_annotations")
            .down_revision
        )
        command.upgrade(config, parent)
        assert "annotations" not in inspect(connection).get_table_names()
        command.upgrade(config, "0005_annotations")
        assert "annotations" in inspect(connection).get_table_names()

    target = ChartTarget("experiment", "prediction", "experiment", "5")
    other = ChartTarget("experiment", "prediction", "experiment", "6")
    with Session(engine) as session, session.begin():
        note = add_annotation(session, target, "解释基线，不修改分数。")
        note_id, created = note.id, note.created_at
        assert not list_annotations(session, other)

    with Session(engine) as session, session.begin():
        assert [note.id for note in list_annotations(session, target)] == [note_id]
        edited = update_annotation(session, note_id, "逐点解释。")
        assert edited.created_at == created and edited.updated_at >= created

    with Session(engine) as session, session.begin():
        assert list_annotations(session, target)[0].body == "逐点解释。"
        delete_annotation(session, note_id)
        assert not list_annotations(session, target)
        with pytest.raises(LookupError):
            update_annotation(session, note_id, "不存在")

    with engine.begin() as connection:
        config = _config(connection)
        command.downgrade(config, parent)
        assert "annotations" not in inspect(connection).get_table_names()
        assert "custom_models" in inspect(connection).get_table_names()
