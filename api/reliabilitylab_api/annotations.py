"""Database operations for user notes. Callers own transaction boundaries."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from reliabilitylab_api.models import Annotation


@dataclass(frozen=True)
class ChartTarget:
    """A stable chart identifier scoped to a dataset or experiment."""

    page: str
    chart: str
    object_kind: Literal["dataset", "experiment"]
    object_id: str


def list_annotations(session: Session, target: ChartTarget) -> list[Annotation]:
    """Fetch notes for exactly this chart, ordered by creation."""
    statement = select(Annotation).where(
        Annotation.page == target.page,
        Annotation.chart == target.chart,
        Annotation.object_kind == target.object_kind,
        Annotation.object_id == target.object_id,
    )
    return list(
        session.scalars(statement.order_by(Annotation.created_at, Annotation.id))
    )


def add_annotation(session: Session, target: ChartTarget, body: str) -> Annotation:
    """Store a note without writing to its target."""
    now = datetime.now(UTC).replace(tzinfo=None)
    note = Annotation(
        page=target.page,
        chart=target.chart,
        object_kind=target.object_kind,
        object_id=target.object_id,
        body=body,
        created_at=now,
        updated_at=now,
    )
    session.add(note)
    session.flush()
    return note


def update_annotation(session: Session, note_id: int, body: str) -> Annotation:
    """Update only note text. Raise LookupError if the note no longer exists."""
    note = session.get(Annotation, note_id)
    if note is None:
        raise LookupError(f"找不到批注：{note_id}")
    note.body = body
    note.updated_at = datetime.now(UTC).replace(tzinfo=None)
    session.flush()
    return note


def delete_annotation(session: Session, note_id: int) -> None:
    """Delete only the note. Raise LookupError if it no longer exists."""
    note = session.get(Annotation, note_id)
    if note is None:
        raise LookupError(f"找不到批注：{note_id}")
    session.delete(note)
    session.flush()
