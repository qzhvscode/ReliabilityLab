"""Rolling CLI exports the same model/point data used for scoring."""

import csv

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
    assert (tmp_path / "rolling_common.csv").exists()
    assert (tmp_path / "rolling_forecasts.png").stat().st_size > 0
    assert (tmp_path / "rolling_absolute_errors.png").stat().st_size > 0
