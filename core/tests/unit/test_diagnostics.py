"""Accuracy bars and residual distribution plots (P2, P3)."""

import pytest

from reliabilitylab.models.base import FitStatus, IntervalForecast, PredStatus
from reliabilitylab.validation.metrics import MetricSet, compute_metrics
from reliabilitylab.validation.rolling import RollingPoint, RollingResult
from reliabilitylab.viz.diagnostics import (
    build_accuracy_figure,
    build_residual_figure,
    plot_accuracy_bars,
    plot_residual_distributions,
)


def _metric(mae, ae, mspe, rmse, r2, n=5):
    return MetricSet(mae, ae, mspe, rmse, r2, n, n, 0, 0)


def _result(residuals):
    actuals = [50.0 + value for value in residuals]
    points = tuple(
        RollingPoint(
            i,
            actuals[i],
            IntervalForecast(i + 1, None, None, PredStatus.OK, point=50.0),
            False,
            FitStatus.OK,
            None,
        )
        for i in range(len(residuals))
    )
    return RollingResult(points, compute_metrics(actuals, [50.0] * len(residuals)), None, {})


def test_accuracy_bars_match_values_and_negative_r2(tmp_path):
    """P2: bar heights equal the metric values and a negative R² points downward."""
    metrics = {
        "A": _metric(1.0, 0.1, 0.2, 1.5, 0.5),
        "B": _metric(2.0, 0.3, 0.4, 2.5, -0.2),
    }
    fig, values = build_accuracy_figure(metrics, order=["A", "B"])
    assert values["A"]["mae"] == 1.0 and values["B"]["r2"] == -0.2
    r2_axis = next(axis for axis in fig.axes if axis.get_title() == "R²")
    heights = [patch.get_height() for patch in r2_axis.patches]
    assert heights == pytest.approx([0.5, -0.2])
    assert heights[1] < 0
    assert [axis.get_title() for axis in fig.axes] == ["MAE", "AE", "MSPE", "RMSE", "R²"]

    path = plot_accuracy_bars(metrics, tmp_path, order=["A", "B"])
    assert path.stat().st_size > 0


def test_residual_plot_handles_short_result(tmp_path):
    """P3: plotting a short result does not fail and reports the missing test."""
    results = {"SHORT": _result([1.0, 2.0, 3.0, 4.0, 5.0])}
    fig, tests = build_residual_figure(results)
    assert tests["SHORT"].ljung_box_p is None
    assert "少于 10" in tests["SHORT"].note
    assert len(fig.axes) >= 1

    path = plot_residual_distributions(results, tmp_path)
    assert path.stat().st_size > 0


def test_residual_plot_with_white_noise(tmp_path):
    import numpy as np

    results = {"WHITE": _result(np.random.default_rng(0).normal(size=40))}
    fig, tests = build_residual_figure(results)
    assert tests["WHITE"].ljung_box_p is not None
    assert fig.axes[0].get_title().startswith("WHITE")
    assert plot_residual_distributions(results, tmp_path).stat().st_size > 0
