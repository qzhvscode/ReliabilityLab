"""Time-ordered holdout evaluation with frozen fitted parameters."""

from dataclasses import dataclass
from typing import Literal

from reliabilitylab.data.contracts import EventData, from_failure_times
from reliabilitylab.models.base import FitConfig, FitResult, IntervalForecast, ReliabilityModel
from reliabilitylab.validation.metrics import MetricSet, compute_metrics


@dataclass(frozen=True)
class HoldoutSpec:
    """Training and test lengths and prediction information policy."""

    n_train: int
    n_test: int
    mode: Literal["multistep", "conditional"] = "conditional"


@dataclass(frozen=True)
class HoldoutPoint:
    """Observed interval, forecast and value selected for scoring."""

    index: int
    actual: float
    forecast: IntervalForecast
    predicted: float | None


@dataclass(frozen=True)
class HoldoutResult:
    """Fit, ordered predictions and metrics from a single model."""

    fit: FitResult
    points: tuple[HoldoutPoint, ...]
    metrics: MetricSet
    mode: str


def run_holdout(
    model: ReliabilityModel, data: EventData, spec: HoldoutSpec, config: FitConfig
) -> HoldoutResult:
    """Fit only training events and evaluate the following events in order."""
    if not isinstance(data, EventData):
        raise ValueError("holdout requires event data")
    if spec.n_train < 1 or spec.n_test < 1 or spec.n_train + spec.n_test > data.n:
        raise ValueError("invalid training/test window")
    if spec.mode not in ("conditional", "multistep"):
        raise ValueError("invalid prediction mode")
    train = from_failure_times(data.times[: spec.n_train], unit=data.unit)
    fit = model.fit(train, config)
    if spec.mode == "multistep":
        forecasts = model.predict(spec.n_test)
    else:
        forecasts = [
            model.predict_next(from_failure_times(data.times[: spec.n_train + j], unit=data.unit))
            for j in range(spec.n_test)
        ]
    points = []
    for j, forecast in enumerate(forecasts):
        actual = float(data.intervals[spec.n_train + j])
        predicted = (
            (forecast.mean if model.name == "JM" else forecast.median)
            if spec.mode == "multistep"
            else forecast.median
        )
        points.append(HoldoutPoint(spec.n_train + j + 1, actual, forecast, predicted))
    return HoldoutResult(
        fit,
        tuple(points),
        compute_metrics([p.actual for p in points], [p.predicted for p in points]),
        spec.mode,
    )
