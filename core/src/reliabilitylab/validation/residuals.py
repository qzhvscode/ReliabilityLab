"""Residual description and white-noise tests for holdout or rolling results."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
from scipy.stats import skew

from reliabilitylab.data.stationarity import runs_test
from reliabilitylab.models.base import PredStatus
from reliabilitylab.validation.holdout import HoldoutResult
from reliabilitylab.validation.rolling import RollingResult

type EvaluationResult = HoldoutResult | RollingResult


@dataclass(frozen=True)
class ResidualTest:
    """Residual summary; tests are ``None`` when fewer than ten points are usable."""

    model: str
    n: int
    mean: float | None
    std: float | None
    skewness: float | None
    ljung_box_p: float | None
    ljung_box_lag: int | None
    runs_z: float | None
    note: str = ""


def residual_series(result: EvaluationResult) -> tuple[float, ...]:
    """Return ``actual − point`` for every finite OK forecast, without reordering."""
    residuals = []
    for point in result.points:
        forecast = point.forecast
        if (
            forecast.status is PredStatus.OK
            and forecast.point is not None
            and math.isfinite(forecast.point)
        ):
            residuals.append(float(point.actual) - float(forecast.point))
    return tuple(residuals)


def residual_test(model: str, result: EvaluationResult) -> ResidualTest:
    """Describe residuals and apply Ljung–Box and runs tests when n ≥ 10."""
    return residual_summary(model, residual_series(result))


def residual_summary(model: str, values: Sequence[float]) -> ResidualTest:
    """Describe a residual series and apply Ljung–Box and runs tests when n ≥ 10.

    Accepts values that were rebuilt from persisted predictions, so the API and
    the report apply exactly the same thresholds and notes.
    """
    n = len(values)
    if n == 0:
        return ResidualTest(model, 0, None, None, None, None, None, None, "没有有效预测点")
    data = np.asarray(values, dtype=float)
    mean = float(np.mean(data))
    std = float(np.std(data, ddof=1)) if n > 1 else None
    skewness = None
    if n > 2 and std is not None and std > 0:
        value = float(skew(data, bias=False))
        skewness = value if math.isfinite(value) else None
    notes = []
    if n < 10:
        notes.append(f"有效点少于 10 个（{n} 个），未做检验")
        return ResidualTest(model, n, mean, std, skewness, None, None, None, "；".join(notes))

    lag = max(1, min(10, n // 5))
    try:
        from statsmodels.stats.diagnostic import acorr_ljungbox

        frame = acorr_ljungbox(data, lags=[lag], return_df=True)
        ljung_box_p = float(frame["lb_pvalue"].iloc[0])
    except Exception as exc:  # pragma: no cover - defensive for statsmodels changes
        ljung_box_p = None
        notes.append(f"Ljung–Box 不可用：{type(exc).__name__}: {exc}")
    try:
        runs_z = float(runs_test(data).z)
    except ValueError as exc:
        runs_z = None
        notes.append(f"游程检验不可用：{exc}")
    return ResidualTest(model, n, mean, std, skewness, ljung_box_p, lag, runs_z, "；".join(notes))


def residual_tests(
    results: Mapping[str, EvaluationResult], order: list[str] | tuple[str, ...] | None = None
) -> dict[str, ResidualTest]:
    """Run :func:`residual_test` for each model in the requested order."""
    names = list(order) if order is not None else list(results)
    return {name: residual_test(name, results[name]) for name in names}
