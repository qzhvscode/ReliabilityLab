"""Leakage-free rolling one-step forecasts and common-point comparison."""

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from reliabilitylab.data.contracts import EventData, from_failure_times
from reliabilitylab.models.base import FitConfig, FitResult, FitStatus, IntervalForecast, PredStatus
from reliabilitylab.validation.metrics import MetricSet, compute_metrics


@dataclass(frozen=True)
class RollingSpec:
    """First history length, refit interval and last predicted failure index."""

    start: int | None = None
    refit_every: int = 1
    end: int | None = None


@dataclass(frozen=True)
class RollingPoint:
    """Prediction after i events; target index is i + 1."""

    i: int
    actual: float
    forecast: IntervalForecast
    refitted: bool
    fit_status: FitStatus
    fit: FitResult | None

    @property
    def index(self) -> int:
        """The one-based target failure index."""
        return self.i + 1


@dataclass(frozen=True)
class RollingResult:
    """Individual forecasts and metrics across available predictions."""

    points: tuple[RollingPoint, ...]
    metrics: MetricSet
    fit: FitResult | None
    tuning: dict


@dataclass(frozen=True)
class CommonBoard:
    """Individual metrics and metrics/ranks on the shared target indices."""

    indices: tuple[int, ...]
    individual: dict[str, MetricSet]
    common: dict[str, MetricSet]
    ranks: dict[str, int | None]
    warning: str


def run_rolling(
    model_factory: Callable, data: EventData, spec: RollingSpec, config: FitConfig
) -> RollingResult:
    """Refit on history only; failed fits or predictions remain explicit and isolated."""
    if not isinstance(data, EventData):
        raise ValueError("rolling requires event data")
    start = spec.start if spec.start is not None else max(math.ceil(data.n / 2), 20)
    end = spec.end if spec.end is not None else data.n
    if not 1 <= start < end <= data.n or spec.refit_every < 1:
        raise ValueError("invalid rolling window or refit interval")
    model = model_factory()
    fit = None
    points = []
    for i in range(start, end):
        history = from_failure_times(data.times[:i], unit=data.unit)
        refitted = (
            (i - start) % spec.refit_every == 0 or fit is None or fit.status is not FitStatus.OK
        )
        if refitted:
            try:
                fit = model.fit(history, config)
            except Exception as exc:
                fit = FitResult(
                    getattr(model, "name", type(model).__name__),
                    {},
                    None,
                    math.nan,
                    math.nan,
                    i,
                    FitStatus.FAILED,
                    (f"{type(exc).__name__}: {exc}",),
                    "",
                    0.0,
                )
        if fit.status is FitStatus.OK:
            try:
                forecast = model.predict_next(history)
            except Exception as exc:
                forecast = IntervalForecast(
                    i + 1, None, None, PredStatus.FAILED, reason=f"{type(exc).__name__}: {exc}"
                )
        else:
            forecast = IntervalForecast(
                i + 1, None, None, PredStatus.NOT_FITTED, reason="; ".join(fit.warnings)
            )
        if forecast.status is PredStatus.OK and (
            forecast.point is None or not math.isfinite(forecast.point)
        ):
            forecast = IntervalForecast(
                i + 1,
                None,
                None,
                PredStatus.FAILED,
                basis=forecast.basis,
                reason="missing or non-finite point",
            )
        points.append(
            RollingPoint(i, float(data.intervals[i]), forecast, refitted, fit.status, fit)
        )
    metrics = compute_metrics(
        [p.actual for p in points],
        [p.forecast.point if p.forecast.status is PredStatus.OK else None for p in points],
    )
    return RollingResult(tuple(points), metrics, fit, {})


def compare_rolling(results: Mapping[str, RollingResult]) -> CommonBoard:
    """Rank by MAE on indices with finite OK predictions for every supplied model."""
    if not results:
        raise ValueError("at least one model result is required")
    maps = {name: {p.index: p for p in result.points} for name, result in results.items()}
    valid = [
        {
            idx
            for idx, p in points.items()
            if p.forecast.status is PredStatus.OK
            and p.forecast.point is not None
            and math.isfinite(p.forecast.point)
        }
        for points in maps.values()
    ]
    common_indices = tuple(sorted(set.intersection(*valid)))
    for i in common_indices:
        if len({points[i].actual for points in maps.values()}) != 1:
            raise ValueError("models have different observations at a shared index")
    common = {}
    for name, points in maps.items():
        common[name] = compute_metrics(
            [points[i].actual for i in common_indices],
            [points[i].forecast.point for i in common_indices],
        )
    ranked = sorted((m.mae, name) for name, m in common.items() if m.mae is not None)
    ranks = {name: None for name in results}
    for rank, (_, name) in enumerate(ranked, 1):
        ranks[name] = rank
    return CommonBoard(
        common_indices,
        {k: v.metrics for k, v in results.items()},
        common,
        ranks,
        "共同评分点不足，排名不可靠" if len(common_indices) < 10 else "",
    )
