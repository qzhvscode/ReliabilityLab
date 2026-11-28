"""Notes survive commits and stay scoped to their chart and object."""

import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session
from test_database import migrate

from reliabilitylab_api.annotations import (
    ChartTarget,
    add_annotation,
    delete_annotation,
    list_annotations,
    update_annotation,
)


def test_annotations_migration_and_roundtrip():
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        migrate(connection, "up")
        assert "annotations" in inspect(connection).get_table_names()

    target = ChartTarget("diagnose", "plr", "experiment", "5")
    other = ChartTarget("diagnose", "plr", "experiment", "6")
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
        migrate(connection, "down")
        assert "annotations" not in inspect(connection).get_table_names()
