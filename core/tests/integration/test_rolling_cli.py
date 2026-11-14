"""Rolling CLI exports the same model/point data used for scoring."""

import csv
import math

import pytest
from typer.testing import CliRunner

from reliabilitylab.cli import app
from reliabilitylab.validation.metrics import MetricSet
from reliabilitylab.viz.diagnostics import LABELS, METRICS, build_accuracy_figure


def test_accuracy_bars_match_common_csv(tmp_path):
    """P2: every bar height equals the value written to ``rolling_common.csv``."""
    result = CliRunner().invoke(
        app,
        ["board", "rolling", "ntds", "--start", "26", "--models", "jm,go", "--out", str(tmp_path)],
    )
    assert result.exit_code == 0, result.output
    with (tmp_path / "rolling_common.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    metrics = {
        row["model"]: MetricSet(
            *(float(row[name]) for name in ("mae", "ae", "mspe", "rmse", "r2")),
            int(row["n_total"]),
            int(row["n_used"]),
            int(row["n_missing_pred"]),
            int(row["n_ae_undefined"]),
        )
        for row in rows
    }
    order = [row["model"] for row in rows]
    fig, _ = build_accuracy_figure(metrics, order=order)
    axes = {axis.get_title(): axis for axis in fig.axes}
    assert set(axes) == {LABELS[metric] for metric in METRICS}
    for metric in METRICS:
        heights = [patch.get_height() for patch in axes[LABELS[metric]].patches]
        expected = [float(row[metric]) for row in rows]
        assert heights == pytest.approx(expected, nan_ok=True)
        assert all(
            math.isclose(height, value, rel_tol=1e-12, abs_tol=1e-12)
            for height, value in zip(heights, expected, strict=True)
            if not math.isnan(value)
        )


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
    assert (tmp_path / "accuracy_bars.png").stat().st_size > 0
    assert (tmp_path / "residual_distributions.png").stat().st_size > 0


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
