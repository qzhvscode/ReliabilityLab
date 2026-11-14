"""Rolling CLI exports the same model/point data used for scoring."""

import csv

import pytest
from typer.testing import CliRunner

from reliabilitylab.cli import app


def test_rolling_cli_and_exports(tmp_path):
    result = CliRunner().invoke(
        app,
        ["board", "rolling", "ntds", "--start", "26", "--models", "jm,go", "--out", str(tmp_path)],
    )
    assert result.exit_code == 0, result.output
    assert "共同评分点数" in result.output
    with (tmp_path / "rolling_predictions.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 16 and {r["model"] for r in rows} == {"JM", "GO"}
    assert float(rows[0]["point"]) > 0
    for name in ("rolling_common.csv", "rolling_comparable.csv"):
        with (tmp_path / name).open(encoding="utf-8-sig", newline="") as f:
            scores = list(csv.DictReader(f))
        assert scores and "n_boundary" in scores[0] and "rank" in scores[0]
    with (tmp_path / "rolling_excluded.csv").open(encoding="utf-8-sig", newline="") as f:
        assert csv.DictReader(f).fieldnames == ["model", "coverage", "reason"]
    assert (tmp_path / "rolling_forecasts.png").stat().st_size > 0
    assert (tmp_path / "rolling_absolute_errors.png").stat().st_size > 0


def test_rolling_cli_with_ensembles(tmp_path):
    result = CliRunner().invoke(
        app,
        [
            "board",
            "rolling",
            "ntds",
            "--start",
            "26",
            "--models",
            "jm,go",
            "--ensemble",
            "--out",
            str(tmp_path),
        ],
    )
    assert result.exit_code == 0, result.output
    with (tmp_path / "rolling_predictions.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    ensemble_names = {row["model"] for row in rows if row["model"].startswith("ENS-")}
    assert ensemble_names == {"ENS-EQ", "ENS-MSE", "ENS-VAR", "ENS-PLR"}
    for row in rows:
        if row["model"].startswith("ENS-") and row["weights"]:
            assert sum(
                float(item.split("=")[1]) for item in row["weights"].split(";")
            ) == pytest.approx(1.0, abs=1e-5)
            assert set(row["members"].split(";")) <= {"JM", "GO"}
    assert (tmp_path / "rolling_common.csv").stat().st_size > 0
