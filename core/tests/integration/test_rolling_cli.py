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
    for name in ("rolling_common.csv", "rolling_comparable.csv"):
        with (tmp_path / name).open(encoding="utf-8-sig", newline="") as f:
            scores = list(csv.DictReader(f))
        assert scores and "n_boundary" in scores[0] and "rank" in scores[0]
    with (tmp_path / "rolling_excluded.csv").open(encoding="utf-8-sig", newline="") as f:
        assert csv.DictReader(f).fieldnames == ["model", "coverage", "reason"]
    assert (tmp_path / "rolling_forecasts.png").stat().st_size > 0
    assert (tmp_path / "rolling_absolute_errors.png").stat().st_size > 0
