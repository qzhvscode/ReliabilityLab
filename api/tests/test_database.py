"""Migration and data/experiment round-trip tests for SQLite and optional MySQL."""

import math
import os
from datetime import datetime
from dataclasses import replace
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from reliabilitylab.experiment import ExperimentSpec, run_experiment
from reliabilitylab.models.base import FitStatus, PredStatus
from reliabilitylab_api.models import Dataset, Experiment, Observation
from reliabilitylab_api.repository import (
    import_datasets,
    load_experiment,
    save_experiment,
)
from sqlalchemy import create_engine, func, inspect, select, text
from sqlalchemy.orm import Session

API_ROOT = Path(__file__).resolve().parents[1]


def migrate(connection, direction):
    config = Config(str(API_ROOT / "alembic.ini"))
    config.attributes["connection"] = connection
    (command.upgrade if direction == "up" else command.downgrade)(
        config, "head" if direction == "up" else "base"
    )


def test_migration_upgrade_and_downgrade():
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        migrate(connection, "up")
        assert {
            "datasets",
            "observations",
            "experiments",
            "model_runs",
            "predictions",
            "metrics",
        } <= set(inspect(connection).get_table_names())
        migrate(connection, "down")
        assert not (
            {
                "datasets",
                "observations",
                "experiments",
                "model_runs",
                "predictions",
                "metrics",
            }
            & set(inspect(connection).get_table_names())
        )


def exercise_roundtrip(engine):
    from sqlalchemy import MetaData, Table

    with engine.begin() as connection:
        config = Config(str(API_ROOT / "alembic.ini"))
        config.attributes["connection"] = connection
        assert ScriptDirectory.from_config(config).get_heads() == ["0006_model_advice"]
        command.upgrade(config, "0005_annotations")
        notes = Table("annotations", MetaData(), autoload_with=connection)
        now = datetime(2026, 1, 1)
        connection.execute(
            notes.insert().values(
                page="dataset",
                chart="cumulative",
                object_kind="dataset",
                object_id="ntds",
                body="批注在 0006 升降级后仍应保留",
                created_at=now,
                updated_at=now,
            )
        )
        table = Table("custom_models", MetaData(), autoload_with=connection)
        connection.execute(
            table.insert().values(
                key="legacy", expression="a*t", created_at=datetime(2026, 1, 1)
            )
        )
        command.upgrade(config, "head")
        assert MigrationContext.configure(connection).get_current_heads() == (
            "0006_model_advice",
        )
        table = Table("custom_models", MetaData(), autoload_with=connection)
        row = connection.execute(select(table)).one()
        assert (row.display_name, row.scope, row.source) == (
            "legacy",
            "library",
            "user",
        )
    with Session(engine) as session, session.begin():
        n = import_datasets(session)
        count = session.scalar(select(func.count()).select_from(Observation))
        assert import_datasets(session) == n
        assert session.scalar(select(func.count()).select_from(Observation)) == count
        sys1 = session.scalar(select(Dataset).where(Dataset.name == "sys1"))
        assert (
            session.scalar(
                select(func.count())
                .select_from(Observation)
                .where(Observation.dataset_id == sys1.id)
            )
            == 136
        )
        result = run_experiment(
            ExperimentSpec("ntds", ("jm", "go", "mo"), "holdout", n_train=26, n_test=5)
        )
        saved = save_experiment(session, result)
        restored = load_experiment(session, saved)
        assert restored["dataset_sha256"] == result.dataset_sha256
        for name, model in result.results.items():
            assert restored["runs"][name]["status"] == model.fit.status.value
            for metric in ("mae", "ae", "mspe", "rmse", "r2"):
                expected = getattr(model.metrics, metric)
                actual = restored["runs"][name]["metrics"]["all"][metric]["value"]
                if expected is None:
                    assert actual is None
                else:
                    assert actual == pytest.approx(expected)
            assert len(restored["runs"][name]["predictions"]) == 5
        # Data-driven fit contains NaN likelihood/AIC: SQL NULL plus explicit marker, then NaN.
        result = run_experiment(
            ExperimentSpec("ntds", ("gm11",), "holdout", n_train=26, n_test=5)
        )
        saved = save_experiment(session, result)
        raw = session.execute(
            text("SELECT log_lik, aic FROM model_runs WHERE experiment_id=:id"),
            {"id": saved},
        ).one()
        assert raw == (None, None)
        restored = load_experiment(session, saved)
        assert math.isnan(restored["runs"]["GM11"]["log_lik"])
        assert math.isnan(restored["runs"]["GM11"]["aic"])
        assert (
            restored["runs"]["GM11"]["status"]
            == result.results["GM11"].fit.status.value
        )
        model = result.results["GM11"]
        unusual = replace(model.fit, log_lik=float("inf"), aic=float("-inf"))
        modified = replace(result, results={"GM11": replace(model, fit=unusual)})
        saved_inf = save_experiment(session, modified)
        raw_inf = session.execute(
            text("SELECT log_lik, aic FROM model_runs WHERE experiment_id=:id"),
            {"id": saved_inf},
        ).one()
        assert raw_inf == (None, None)
        restored_inf = load_experiment(session, saved_inf)["runs"]["GM11"]
        assert restored_inf["log_lik"] == float("inf")
        assert restored_inf["aic"] == float("-inf")

        from reliabilitylab.validation.rolling import RollingSpec

        rolling = run_experiment(
            ExperimentSpec(
                "ntds", ("jm", "go"), "rolling", rolling=RollingSpec(26, end=28)
            )
        )
        saved = save_experiment(session, rolling)
        restored = load_experiment(session, saved)
        assert restored["common"]["indices"] == list(rolling.common.indices)
        for name in rolling.results:
            assert {"all", "common", "comparable"} <= set(
                restored["runs"][name]["metrics"]
            )
            assert restored["runs"][name]["predictions"][0]["fit"] is not None
        with pytest.raises(LookupError):
            load_experiment(session, -1)
    with engine.begin() as connection:
        config = Config(str(API_ROOT / "alembic.ini"))
        config.attributes["connection"] = connection
        command.downgrade(config, "0005_annotations")
        assert MigrationContext.configure(connection).get_current_heads() == (
            "0005_annotations",
        )
        table = Table("custom_models", MetaData(), autoload_with=connection)
        assert "scope" not in table.c
        assert connection.execute(select(table.c.key)).scalar_one() == "legacy"
        notes = Table("annotations", MetaData(), autoload_with=connection)
        assert connection.execute(select(notes.c.body)).scalar_one() == (
            "批注在 0006 升降级后仍应保留"
        )
        command.downgrade(config, "base")
        assert set(inspect(connection).get_table_names()) <= {"alembic_version"}


def test_sqlite_repository():
    exercise_roundtrip(create_engine("sqlite://"))


@pytest.mark.slow
def test_mysql_repository():
    url = os.getenv("RLAB_MYSQL_URL")
    if not url:
        pytest.skip("RLAB_MYSQL_URL not configured")
    engine = create_engine(url)
    # Never destroy existing user tables: integration target must be dedicated and empty.
    if set(inspect(engine).get_table_names()) - {"alembic_version"}:
        pytest.fail("MySQL integration target must be an empty dedicated database")
    try:
        exercise_roundtrip(engine)
    finally:
        engine.dispose()


def test_dataset_reimport_refreshes_metadata_and_changed_bytes(tmp_path):
    import hashlib
    import shutil

    import yaml
    from reliabilitylab.data.registry import DEFAULT_ROOT

    target = tmp_path / "ntds"
    shutil.copytree(DEFAULT_ROOT / "ntds", target)
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        migrate(connection, "up")
    with Session(engine) as session, session.begin():
        assert import_datasets(session, tmp_path) == 1
        dataset = session.scalar(select(Dataset).where(Dataset.name == "ntds"))
        count = session.scalar(select(func.count()).select_from(Observation))
        info_path = target / "metadata.yaml"
        info = yaml.safe_load(info_path.read_text(encoding="utf-8"))
        info["notes"] = "test metadata update"
        info_path.write_text(yaml.safe_dump(info, allow_unicode=True), encoding="utf-8")
        import_datasets(session, tmp_path)
        assert dataset.notes == "test metadata update"
        assert session.scalar(select(func.count()).select_from(Observation)) == count
        # Change only the disposable fixture copy, then update its checksum.
        csv_path = target / "data.csv"
        raw = csv_path.read_bytes().replace(b"interval\n9\n", b"interval\n8\n", 1)
        csv_path.write_bytes(raw)
        info["sha256"] = hashlib.sha256(raw).hexdigest()
        info_path.write_text(yaml.safe_dump(info, allow_unicode=True), encoding="utf-8")
        import_datasets(session, tmp_path)
        first = session.scalar(
            select(Observation).where(
                Observation.dataset_id == dataset.id, Observation.idx == 1
            )
        )
        assert first.value == 8.0 and dataset.sha256 == info["sha256"]
        assert session.scalar(select(func.count()).select_from(Observation)) == count


def _small_holdout_result():
    """One cheap, fully predicted experiment used by the status/version tests."""
    return run_experiment(
        ExperimentSpec("ntds", ("jm",), "holdout", n_train=26, n_test=5)
    )


def _with_first_forecast(result, status, point):
    run = result.results["JM"]
    points = tuple(
        replace(p, forecast=replace(p.forecast, status=status, point=point))
        if i == 0
        else p
        for i, p in enumerate(run.points)
    )
    return replace(result, results={"JM": replace(run, points=points)})


def test_save_experiment_rejects_stale_dataset_sha256():
    """M1: a run against updated registry data must not inherit the DB checksum."""
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        migrate(connection, "up")
    with Session(engine) as session, session.begin():
        import_datasets(session)
        result = _small_holdout_result()
        dataset = session.scalar(select(Dataset).where(Dataset.name == "ntds"))
        expected = result.dataset_sha256
        assert expected == dataset.sha256

        # Review case: manually alter the DB row's checksum; save must be refused.
        dataset.sha256 = "0" * 64
        with pytest.raises(ValueError, match="数据集已更新.*import_datasets"):
            save_experiment(session, result)
        assert session.scalar(select(func.count()).select_from(Experiment)) == 0

        dataset.sha256 = expected
        # Realistic failure: registry CSV updated, but the DB row was not re-imported.
        stale_result = replace(result, dataset_sha256="f" * 64)
        with pytest.raises(ValueError, match="数据集已更新.*import_datasets"):
            save_experiment(session, stale_result)
        assert session.scalar(select(func.count()).select_from(Experiment)) == 0

        saved = save_experiment(session, result)
        assert load_experiment(session, saved)["dataset_sha256"] == expected
        assert session.get(Experiment, saved).dataset_sha256 == expected


def test_experiment_status_has_three_tiers():
    """S1: legitimate missing forecasts are not reported as program failures."""
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        migrate(connection, "up")
    with Session(engine) as session, session.begin():
        import_datasets(session)
        base = _small_holdout_result()
        legitimate_gap = _with_first_forecast(base, PredStatus.NO_FINITE_MEDIAN, None)
        exhausted = _with_first_forecast(base, PredStatus.EXHAUSTED, None)
        failed_forecast = _with_first_forecast(base, PredStatus.FAILED, None)
        failed_fit = replace(
            base,
            results={
                "JM": replace(
                    base.results["JM"],
                    fit=replace(base.results["JM"].fit, status=FitStatus.FAILED),
                )
            },
        )
        for result, expected in (
            (base, "ok"),
            (legitimate_gap, "ok_with_missing"),
            (exhausted, "ok_with_missing"),
            (failed_forecast, "partial_failure"),
            (failed_fit, "partial_failure"),
        ):
            experiment_id = save_experiment(session, result)
            assert load_experiment(session, experiment_id)["status"] == expected
