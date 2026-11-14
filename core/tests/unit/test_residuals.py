"""Residual summaries and white-noise tests (P1, P3)."""

import math

import numpy as np
import pytest

from reliabilitylab.models.base import FitStatus, IntervalForecast, PredStatus
from reliabilitylab.validation.metrics import compute_metrics
from reliabilitylab.validation.residuals import residual_series, residual_test
from reliabilitylab.validation.rolling import RollingPoint, RollingResult


def _result(residuals):
    actuals = [100.0 + value for value in residuals]
    preds = [100.0] * len(residuals)
    points = tuple(
        RollingPoint(
            i,
            actuals[i],
            IntervalForecast(i + 1, None, None, PredStatus.OK, point=preds[i]),
            False,
            FitStatus.OK,
            None,
        )
        for i in range(len(residuals))
    )
    return RollingResult(points, compute_metrics(actuals, preds), None, {})


def test_white_noise_is_not_rejected():
    """P1: a seeded white-noise residual series has Ljung–Box p > 0.05."""
    noise = np.random.default_rng(0).normal(size=100)
    result = residual_test("WHITE", _result(noise))
    assert result.n == 100
    assert result.ljung_box_p is not None and result.ljung_box_p > 0.05
    assert result.ljung_box_lag == 10
    assert result.runs_z is not None
    assert result.mean == pytest.approx(0.0, abs=0.2)


def test_ar1_residual_is_rejected():
    """P1: AR(1) residuals are autocorrelated and fail the white-noise test."""
    rng = np.random.default_rng(0)
    eps = rng.normal(size=110)
    series = np.zeros(110)
    for i in range(1, 110):
        series[i] = 0.8 * series[i - 1] + eps[i]
    result = residual_test("AR1", _result(series[10:]))
    assert result.ljung_box_p is not None and result.ljung_box_p < 0.05


def test_short_result_reports_only_description():
    """P3: fewer than ten usable points returns None tests with a reason."""
    result = residual_test("SHORT", _result([1.0, 2.0, 3.0, 4.0, 5.0]))
    assert result.n == 5
    assert result.mean == pytest.approx(3.0)
    assert result.std == pytest.approx(math.sqrt(2.5))
    assert result.skewness is not None
    assert result.ljung_box_p is None
    assert result.runs_z is None
    assert "少于 10" in result.note


def test_residual_series_skips_unavailable_predictions():
    points = (
        RollingPoint(
            0,
            10.0,
            IntervalForecast(1, None, None, PredStatus.OK, point=8.0),
            False,
            FitStatus.OK,
            None,
        ),
        RollingPoint(
            1,
            20.0,
            IntervalForecast(2, None, None, PredStatus.NO_FINITE_MEDIAN),
            False,
            FitStatus.OK,
            None,
        ),
        RollingPoint(
            2,
            30.0,
            IntervalForecast(3, None, None, PredStatus.OK, point=31.0),
            False,
            FitStatus.OK,
            None,
        ),
    )
    result = RollingResult(points, compute_metrics([10.0, 20.0, 30.0], [8.0, None, 31.0]), None, {})
    assert residual_series(result) == (2.0, -1.0)
