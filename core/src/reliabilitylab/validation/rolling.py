"""Leakage-free rolling one-step forecasts and common-point comparison."""

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from reliabilitylab.data.contracts import EventData, from_failure_times
from reliabilitylab.models.base import FitConfig, FitResult, FitStatus, IntervalForecast, PredStatus
from reliabilitylab.validation.metrics import MetricSet, compute_metrics


class RunCancelled(Exception):
    """Raised by a progress callback to stop a run; never recorded as a model failure."""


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
    logpdf: float | None = None
    """Predictive log density at the observed interval; used by ensemble PLR weights."""
    weights: dict[str, float] | None = None
    """Per-member weights for an ensemble point; ``None`` for a single model."""
    members: tuple[str, ...] = ()
    """Members that actually contributed to an ensemble point."""
    u: float | None = None
    """Prequential transform F(x) at the observed interval; ``None`` when unavailable."""

    @property
    def index(self) -> int:
        """The one-based target failure index."""
        return self.i + 1


@dataclass(frozen=True)
class RollingResult:
    """Individual forecasts and metrics across available predictions.

    ``final_model`` is the model instance after the last refit, or ``None`` for
    ensembles and synthetic results. It lets callers draw the fitted mean function
    of the fit that actually produced the final window.
    """

    points: tuple[RollingPoint, ...]
    metrics: MetricSet
    fit: FitResult | None
    tuning: dict
    final_model: Any = None


@dataclass(frozen=True)
class CommonBoard:
    """Individual metrics and metrics/ranks on the shared target indices."""

    indices: tuple[int, ...]
    individual: dict[str, MetricSet]
    common: dict[str, MetricSet]
    ranks: dict[str, int | None]
    warning: str
    eligible: tuple[str, ...]
    excluded: dict[str, float]
    comparable_indices: tuple[int, ...]
    comparable: dict[str, MetricSet]
    comparable_ranks: dict[str, int | None]


def run_rolling(
    model_factory: Callable,
    data: EventData,
    spec: RollingSpec,
    config: FitConfig,
    *,
    record_logpdf: bool = False,
    record_prequential: bool = False,
    on_step: Callable[[int, int], None] | None = None,
) -> RollingResult:
    """Refit on history only; failed fits or predictions remain explicit and isolated.

    ``on_step(done, total)`` is called after each forecast and may raise
    :class:`RunCancelled`; it receives no data and cannot influence a result.

    ``record_logpdf`` stores the predictive log density at each observed interval;
    ensembles need it for PLR weights, other evaluations skip the extra work.
    """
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
        readiness = getattr(model, "_prediction_ready", None)
        prior_ready = fit is not None and (
            readiness() if readiness is not None else fit.status is FitStatus.OK
        )
        refitted = (i - start) % spec.refit_every == 0 or not prior_ready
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
        readiness = getattr(model, "_prediction_ready", None)
        ready = readiness() if readiness is not None else fit.status is FitStatus.OK
        if ready:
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
        prequential = None
        if record_prequential and getattr(model, "provides_predictive", False):
            try:
                value = model.predictive_cdf(history, float(data.intervals[i]))
            except Exception:  # not fitted, exhausted, or no finite CDF
                value = None
            if value is not None and math.isfinite(value):
                prequential = float(value)
        logpdf = None
        if record_logpdf and getattr(model, "provides_predictive", False):
            try:
                value = model.predictive_logpdf(history, float(data.intervals[i]))
            except Exception:  # not fitted, EXHAUSTED, or no finite density
                value = None
            if value is not None and math.isfinite(value):
                logpdf = float(value)
        points.append(
            RollingPoint(
                i,
                float(data.intervals[i]),
                forecast,
                refitted,
                fit.status,
                fit,
                logpdf=logpdf,
                u=prequential,
            )
        )
        if on_step is not None:
            on_step(i - start + 1, end - start)
    metrics = compute_metrics(
        [p.actual for p in points],
        [p.forecast.point if p.forecast.status is PredStatus.OK else None for p in points],
    )
    return RollingResult(tuple(points), metrics, fit, {}, model)


def compare_rolling(results: Mapping[str, RollingResult]) -> CommonBoard:
    """Rank by MAE on indices with finite OK predictions for every supplied model."""
    if not results:
        raise ValueError("at least one model result is required")
    maps = {name: {p.index: p for p in result.points} for name, result in results.items()}
    if len({tuple(sorted(points)) for points in maps.values()}) != 1:
        raise ValueError("models have different evaluation windows")
    for i in next(iter(maps.values())):
        if len({points[i].actual for points in maps.values()}) != 1:
            raise ValueError("models have different observations at a shared index")
    valid = {
        name: {
            idx
            for idx, p in points.items()
            if p.forecast.status is PredStatus.OK
            and p.forecast.point is not None
            and math.isfinite(p.forecast.point)
        }
        for name, points in maps.items()
    }
    coverage = {
        name: len(valid[name]) / len(points) if points else 0.0 for name, points in maps.items()
    }
    eligible = tuple(name for name in results if coverage[name] >= 0.5)
    excluded = {name: coverage[name] for name in results if name not in eligible}
    common_indices = tuple(sorted(set.intersection(*(valid[name] for name in results))))
    comparable_indices = (
        tuple(sorted(set.intersection(*(valid[name] for name in eligible)))) if eligible else ()
    )

    def scores(names, indices):
        metrics = {
            name: compute_metrics(
                [maps[name][i].actual for i in indices],
                [maps[name][i].forecast.point for i in indices],
            )
            for name in names
        }
        ranked = sorted((m.mae, name) for name, m in metrics.items() if m.mae is not None)
        ranks = {name: None for name in results}
        for rank, (_, name) in enumerate(ranked, 1):
            ranks[name] = rank
        return metrics, ranks

    common, ranks = scores(results, common_indices)
    comparable, comparable_ranks = scores(eligible, comparable_indices)
    warning = "严格共同评分点不足 10 个，请参考可比共同点" if len(common_indices) < 10 else ""
    if len(comparable_indices) < 10:
        warning += "；可比共同评分点不足 10 个，排名不可靠"
    return CommonBoard(
        common_indices,
        {k: v.metrics for k, v in results.items()},
        common,
        ranks,
        warning,
        eligible,
        excluded,
        comparable_indices,
        comparable,
        comparable_ranks,
    )
