"""H3 (database half): rlab run --save persists through the optional hook."""

from pathlib import Path

from alembic.config import Config
from reliabilitylab.experiment import ExperimentSpec, run_experiment
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from alembic import command
from reliabilitylab_api.models import Experiment
from reliabilitylab_api.save_hook import save_run

API_ROOT = Path(__file__).resolve().parents[1]


def _migrate(engine) -> None:
    config = Config(str(API_ROOT / "alembic.ini"))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")


def test_save_run_imports_datasets_and_persists(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'save.db'}"
    engine = create_engine(url, connect_args={"check_same_thread": False})
    try:
        _migrate(engine)
        monkeypatch.setenv("DATABASE_URL", url)
        result = run_experiment(
            ExperimentSpec("ntds", ("jm",), "holdout", n_train=26, n_test=5)
        )
        saved = save_run(result)
        assert saved >= 1
        with Session(engine) as session:
            assert session.scalar(select(func.count()).select_from(Experiment)) == 1
    finally:
        engine.dispose()


def test_cli_run_save_writes_experiment(tmp_path, monkeypatch):
    """H3 through the CLI: rlab run --save reaches the hook and persists."""
    from reliabilitylab.cli import app
    from typer.testing import CliRunner

    url = f"sqlite:///{tmp_path / 'cli.db'}"
    engine = create_engine(url, connect_args={"check_same_thread": False})
    try:
        _migrate(engine)
        monkeypatch.setenv("DATABASE_URL", url)
        result = CliRunner().invoke(
            app,
            [
                "run",
                "--dataset",
                "ntds",
                "--models",
                "jm",
                "--out",
                str(tmp_path / "out"),
                "--save",
            ],
        )
        assert result.exit_code == 0, result.output
        assert "已写入数据库" in result.output
        with Session(engine) as session:
            assert session.scalar(select(func.count()).select_from(Experiment)) == 1
    finally:
        engine.dispose()
