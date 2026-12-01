"""SQLAlchemy entities, portable between MySQL 8 and SQLite tests."""

from datetime import datetime
from typing import Any, ClassVar

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.mysql import DATETIME, DOUBLE
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Base for all persistence entities."""


Real = Float().with_variant(DOUBLE(asdecimal=False), "mysql")


class Dataset(Base):
    __tablename__ = "datasets"
    __table_args__: ClassVar = {"mysql_charset": "utf8mb4"}
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    data_kind: Mapped[str] = mapped_column(String(40))
    unit: Mapped[str] = mapped_column(String(100))
    n_failures: Mapped[int] = mapped_column(Integer)
    censor_time: Mapped[float | None] = mapped_column(Real)
    source: Mapped[str] = mapped_column(Text)
    license: Mapped[str] = mapped_column(String(200))
    sha256: Mapped[str] = mapped_column(String(64))
    notes: Mapped[str] = mapped_column(Text)
    imported_at: Mapped[datetime] = mapped_column(DateTime)
    observations: Mapped[list["Observation"]] = relationship(
        cascade="all, delete-orphan"
    )


class Observation(Base):
    __tablename__ = "observations"
    __table_args__ = (
        UniqueConstraint("dataset_id", "idx"),
        {"mysql_charset": "utf8mb4"},
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    dataset_id: Mapped[int] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE")
    )
    idx: Mapped[int] = mapped_column(Integer)
    t_start: Mapped[float] = mapped_column(Real)
    t_end: Mapped[float] = mapped_column(Real)
    value: Mapped[float | None] = mapped_column(Real)
    count: Mapped[int | None] = mapped_column(Integer)


class Experiment(Base):
    __tablename__ = "experiments"
    __table_args__: ClassVar = {"mysql_charset": "utf8mb4"}
    id: Mapped[int] = mapped_column(primary_key=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id"))
    mode: Mapped[str] = mapped_column(String(20))
    dataset_sha256: Mapped[str] = mapped_column(String(64))
    spec_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    common_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    seed: Mapped[int] = mapped_column(Integer)
    git_commit: Mapped[str | None] = mapped_column(String(64))
    started_at: Mapped[datetime] = mapped_column(DateTime)
    finished_at: Mapped[datetime] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(40))
    prequential_available: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    """Whether the rolling run recorded ``u`` / ``logpdf`` (added in migration 0003)."""
    runs: Mapped[list["ModelRun"]] = relationship(cascade="all, delete-orphan")


class ModelRun(Base):
    __tablename__ = "model_runs"
    __table_args__ = (
        UniqueConstraint("experiment_id", "model"),
        {"mysql_charset": "utf8mb4"},
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    experiment_id: Mapped[int] = mapped_column(
        ForeignKey("experiments.id", ondelete="CASCADE")
    )
    model: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(40))
    params_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    std_err_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    log_lik: Mapped[float | None] = mapped_column(Real)
    aic: Mapped[float | None] = mapped_column(Real)
    nonfinite_json: Mapped[dict[str, str]] = mapped_column(JSON)
    warnings_json: Mapped[list[str]] = mapped_column(JSON)
    elapsed_s: Mapped[float | None] = mapped_column(Real)
    solver: Mapped[str] = mapped_column(String(100))
    n_obs: Mapped[int] = mapped_column(Integer)
    tuning_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    curve_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    predictions: Mapped[list["Prediction"]] = relationship(cascade="all, delete-orphan")
    metrics: Mapped[list["Metric"]] = relationship(cascade="all, delete-orphan")


class Prediction(Base):
    __tablename__ = "predictions"
    __table_args__ = (UniqueConstraint("run_id", "idx"), {"mysql_charset": "utf8mb4"})
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("model_runs.id", ondelete="CASCADE"))
    idx: Mapped[int] = mapped_column(Integer)
    actual: Mapped[float] = mapped_column(Real)
    point: Mapped[float | None] = mapped_column(Real)
    median: Mapped[float | None] = mapped_column(Real)
    mean: Mapped[float | None] = mapped_column(Real)
    status: Mapped[str] = mapped_column(String(40))
    basis: Mapped[str] = mapped_column(String(40))
    reason: Mapped[str] = mapped_column(Text)
    refitted: Mapped[bool | None]
    fit_status: Mapped[str | None] = mapped_column(String(40))
    fit_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    u: Mapped[float | None] = mapped_column(Real, nullable=True)
    """Prequential transform F(x) at the observed interval."""
    logpdf: Mapped[float | None] = mapped_column(Real, nullable=True)
    """Predictive log density at the observed interval, used by PLR."""


class CustomModel(Base):
    """A user formula that passed the admission tests (migration 0004)."""

    __tablename__ = "custom_models"
    __table_args__ = (
        CheckConstraint(
            "scope IN ('library', 'experiment')", name="ck_custom_models_scope"
        ),
        CheckConstraint(
            "source IN ('user', 'catalog', 'ai')", name="ck_custom_models_source"
        ),
        {"mysql_charset": "utf8mb4"},
    )
    key: Mapped[str] = mapped_column(String(16), primary_key=True)
    expression: Mapped[str] = mapped_column(String(200))
    display_name: Mapped[str] = mapped_column(String(120))
    scope: Mapped[str] = mapped_column(String(16), server_default="library")
    source: Mapped[str] = mapped_column(String(16), server_default="user")
    source_detail: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    retired_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Metric(Base):
    __tablename__ = "metrics"
    __table_args__ = (
        UniqueConstraint("run_id", "scope", "name"),
        {"mysql_charset": "utf8mb4"},
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("model_runs.id", ondelete="CASCADE"))
    scope: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(30))
    value: Mapped[float | None] = mapped_column(Real)
    n_used: Mapped[int] = mapped_column(Integer)
    n_total: Mapped[int] = mapped_column(Integer)
    n_missing_pred: Mapped[int] = mapped_column(Integer)
    n_ae_undefined: Mapped[int] = mapped_column(Integer)


class Annotation(Base):
    """User-authored text attached to one chart and data or experiment object."""

    __tablename__ = "annotations"
    __table_args__ = (
        Index("ix_annotations_target", "object_kind", "object_id", "page", "chart"),
        {"mysql_charset": "utf8mb4"},
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    page: Mapped[str] = mapped_column(String(64))
    chart: Mapped[str] = mapped_column(String(64))
    object_kind: Mapped[str] = mapped_column(String(16))
    object_id: Mapped[str] = mapped_column(String(100))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime().with_variant(DATETIME(fsp=6), "mysql")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime().with_variant(DATETIME(fsp=6), "mysql")
    )
