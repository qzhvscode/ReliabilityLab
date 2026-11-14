"""H5 leakage audit: same members, same test segment, three ways to set the weights.

The courseware sample project builds its combination from test-segment truth: the
weights come from errors (and residuals) measured on the very segment that is then
scored. That makes the combination look better than any member by construction.
This module compares three procedures on identical member forecasts:

``A``
    Leaky, reproducing the sample project: one static weight vector computed from
    **every** test point, then applied to the same points.
``B``
    Honest static: weights from a validation tail inside the training segment.
``C``
    Honest dynamic: step ``i`` uses only the test errors before ``i`` (T4.1 rolling).

All three reuse :mod:`reliabilitylab.ensemble.weights`, so the only difference is
the information set, not the algebra.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from reliabilitylab.data.contracts import EventData, from_failure_times
from reliabilitylab.data.registry import load_dataset
from reliabilitylab.ensemble.rolling import combine_rolling
from reliabilitylab.ensemble.weights import equal_weights, plr_weights, static_weights
from reliabilitylab.models.base import FitStatus, IntervalForecast, PredStatus, ReliabilityModel
from reliabilitylab.solvers import default_fit_config
from reliabilitylab.validation.metrics import MetricSet, compute_metrics
from reliabilitylab.validation.rolling import RollingPoint, RollingResult

APPROACHES = {
    "A": "泄漏版（测试段权重）",
    "B": "静态无泄漏（训练段验证尾段）",
    "C": "动态无泄漏（逐步滚动）",
}


@dataclass(frozen=True)
class Step:
    """One target failure index: observed interval, member prediction and log density."""

    index: int
    actual: float
    point: float | None
    logpdf: float | None = None

    @property
    def valid(self) -> bool:
        return self.point is not None and math.isfinite(self.point)


@dataclass(frozen=True)
class AuditSpec:
    """Windows for the audit; ``tail`` defaults to the tuner's 20% (at least 3 points)."""

    n_train: int
    n_test: int
    tail: int = 0
    methods: tuple[str, ...] = ("equal", "mse", "var", "plr")

    def resolved_tail(self) -> int:
        """Same split as :class:`~reliabilitylab.solvers.tuning.TimeSeriesTuner`.

        A tail that leaves too few points makes the classical models unidentifiable;
        the caller can pass an explicit ``tail`` and the report notes the subset.
        """
        if self.tail:
            return self.tail
        from reliabilitylab.solvers.tuning import TimeSeriesTuner

        try:
            return TimeSeriesTuner().split(self.n_train)[1]
        except ValueError:
            return max(2, self.n_train // 4)


@dataclass(frozen=True)
class AuditRow:
    """One approach × one weighting method."""

    approach: str
    method: str
    metrics: MetricSet
    weights: tuple[tuple[str, float], ...] = ()
    note: str = ""


@dataclass(frozen=True)
class AuditReport:
    """Member metrics and the A/B/C rows on a shared test segment."""

    dataset: str
    spec: AuditSpec
    members: tuple[str, ...]
    single: Mapping[str, MetricSet]
    rows: tuple[AuditRow, ...]

    def best_single(self) -> tuple[str, MetricSet]:
        """Best member by MAE; missing MAE sorts last."""
        return min(
            self.single.items(),
            key=lambda item: (item[1].mae is None, item[1].mae if item[1].mae else math.inf),
        )

    def row(self, approach: str, method: str) -> AuditRow:
        for row in self.rows:
            if row.approach == approach and row.method == method:
                return row
        raise KeyError(f"no audit row for {approach}/{method}")


def _mean_squared(steps: Sequence[Step]) -> float | None:
    values = [(step.actual - step.point) ** 2 for step in steps if step.valid]
    return sum(values) / len(values) if values else None


def weights_from_steps(method: str, series: Mapping[str, Sequence[Step]]) -> dict[str, float]:
    """One static weight vector from the given steps (approaches A and B)."""
    if method == "equal":
        return equal_weights(list(series))
    if method in ("mse", "var"):
        values = {
            name: value for name in series if (value := _mean_squared(series[name])) is not None
        }
        return static_weights(method, values)
    if method == "plr":
        scores = {}
        for name in series:
            logs = [step.logpdf for step in series[name]]
            if any(value is None or not math.isfinite(value) for value in logs):
                continue
            scores[name] = float(sum(log for log in logs if log is not None))
        return plr_weights(scores)
    raise ValueError(f"unknown ensemble method: {method}")


def combine_fixed(
    series: Mapping[str, Sequence[Step]], weights: Mapping[str, float]
) -> tuple[list[float | None], list[dict[str, float]]]:
    """Apply one fixed weight vector; per step renormalise over the valid members."""
    names = [name for name in series if name in weights]
    if not names:
        raise ValueError("no member carries a weight")
    length = {len(series[name]) for name in names}
    if len(length) != 1:
        raise ValueError("members must cover the same steps")
    predictions: list[float | None] = []
    applied: list[dict[str, float]] = []
    for position in range(length.pop()):
        valid = [name for name in names if series[name][position].valid]
        total = sum(weights[name] for name in valid)
        if not valid or total <= 0:
            predictions.append(None)
            applied.append({})
            continue
        step_weights = {name: weights[name] / total for name in valid}
        combined = 0.0
        for name in valid:
            point = series[name][position].point
            assert point is not None  # guaranteed by ``valid``
            combined += step_weights[name] * float(point)
        predictions.append(combined)
        applied.append(step_weights)
    return predictions, applied


def rolling_result(name: str, steps: Sequence[Step]) -> RollingResult:
    """Wrap member steps as a one-model :class:`RollingResult` for dynamic weights."""
    points = tuple(
        RollingPoint(
            step.index - 1,
            step.actual,
            IntervalForecast(
                step.index,
                None,
                None,
                PredStatus.OK if step.valid else PredStatus.FAILED,
                basis="ensemble",
                reason="" if step.valid else "missing member prediction",
                point=step.point,
            ),
            False,
            FitStatus.OK,
            None,
            logpdf=step.logpdf,
        )
        for step in steps
    )
    return RollingResult(
        points,
        compute_metrics([step.actual for step in steps], [step.point for step in steps]),
        None,
        {},
    )


def _dynamic(
    method: str, series: Mapping[str, Sequence[Step]]
) -> tuple[list[float | None], list[dict[str, float]]]:
    """Approach C: weights at step i come only from the errors before i."""
    if method == "plr":
        capable = [
            name for name, steps in series.items() if any(step.logpdf is not None for step in steps)
        ]
        if not capable:
            raise ValueError("PLR requires at least one member with predictive density")
        chosen = {name: series[name] for name in capable}
    else:
        chosen = dict(series)
    combined = combine_rolling(
        {name: rolling_result(name, steps) for name, steps in chosen.items()}, method, warmup=0
    )
    predictions = [
        point.forecast.point if point.forecast.status is PredStatus.OK else None
        for point in combined.points
    ]
    applied = [point.weights or {} for point in combined.points]
    return predictions, applied


def audit_series(
    dataset: str,
    spec: AuditSpec,
    series: Mapping[str, Sequence[Step]],
    tail: Mapping[str, Sequence[Step]],
    single: Mapping[str, MetricSet],
) -> AuditReport:
    """Compare A/B/C on already-collected member series (no fitting)."""
    if not series:
        raise ValueError("audit needs at least one member")
    length = {len(steps) for steps in series.values()}
    if len(length) != 1:
        raise ValueError("members must cover the same test steps")
    actuals = [step.actual for step in series[next(iter(series))]]
    rows = []
    for approach, source in (("A", series), ("B", tail)):
        for method in spec.methods:
            weights = weights_from_steps(method, source)
            if not weights:
                rows.append(
                    AuditRow(
                        approach,
                        method,
                        compute_metrics(actuals, [None] * len(actuals)),
                        (),
                        "没有可用于定权的点",
                    )
                )
                continue
            predictions, applied = combine_fixed(series, weights)
            rows.append(
                AuditRow(
                    approach,
                    method,
                    compute_metrics(actuals, predictions),
                    tuple(sorted(applied[-1].items())) if applied else (),
                    "" if len(weights) == len(series) else "部分成员无可用点，已排除",
                )
            )
    for method in spec.methods:
        if method == "plr" and not any(
            step.logpdf is not None for steps in series.values() for step in steps
        ):
            rows.append(
                AuditRow(
                    "C",
                    method,
                    compute_metrics(actuals, [None] * len(actuals)),
                    (),
                    "没有成员提供预测密度，PLR 不适用",
                )
            )
            continue
        predictions, applied = _dynamic(method, series)
        rows.append(
            AuditRow(
                "C",
                method,
                compute_metrics(actuals, predictions),
                tuple(sorted(applied[-1].items())) if applied else (),
            )
        )
    return AuditReport(
        dataset,
        spec,
        tuple(series),
        dict(single),
        tuple(rows),
    )


def _log_density(model: ReliabilityModel, history: EventData, actual: float) -> float | None:
    if not getattr(model, "provides_predictive", False):
        return None
    try:
        value = model.predictive_logpdf(history, float(actual))
    except (ValueError, ZeroDivisionError, OverflowError):
        return None
    return value if math.isfinite(value) else None


def _predict(
    model: ReliabilityModel, fit_ok: bool, history: EventData, actual: float, index: int
) -> Step:
    if not fit_ok:
        return Step(index, actual, None)
    try:
        forecast = model.predict_next(history)
    except (ValueError, ZeroDivisionError, OverflowError):
        return Step(index, actual, None)
    point = forecast.point if forecast.status is PredStatus.OK else None
    if point is not None and not math.isfinite(point):
        point = None
    return Step(index, actual, point, _log_density(model, history, actual))


def collect(dataset: str, spec: AuditSpec, names: Sequence[str] | None = None) -> AuditReport:
    """Fit once on the training segment and collect member forecasts and densities."""
    data = load_dataset(dataset)
    if not isinstance(data, EventData):
        raise ValueError("leakage audit requires event data")
    if spec.n_train < 1 or spec.n_test < 1 or spec.n_train + spec.n_test > data.n:
        raise ValueError("invalid training/test window")
    tail = spec.resolved_tail()
    if tail >= spec.n_train:
        raise ValueError("validation tail must be shorter than the training segment")
    from reliabilitylab.experiment import model_registry

    registry = model_registry()
    keys = [key.strip().lower() for key in names] if names else list(registry)
    unknown = [key for key in keys if key not in registry]
    if unknown:
        raise ValueError(f"unknown models: {', '.join(unknown)}")
    config = default_fit_config()
    series: dict[str, list[Step]] = {}
    tail_series: dict[str, list[Step]] = {}
    for key in keys:
        name = key.upper()
        model = registry[key]()
        fit = model.fit(from_failure_times(data.times[: spec.n_train], unit=data.unit), config)
        steps = []
        for offset in range(spec.n_test):
            position = spec.n_train + offset
            history = from_failure_times(data.times[:position], unit=data.unit)
            steps.append(
                _predict(
                    model,
                    fit.status is FitStatus.OK,
                    history,
                    float(data.intervals[position]),
                    position + 1,
                )
            )
        series[name] = steps
        tail_model = registry[key]()
        inner = spec.n_train - tail
        tail_fit = tail_model.fit(from_failure_times(data.times[:inner], unit=data.unit), config)
        tail_steps = []
        for offset in range(tail):
            position = inner + offset
            history = from_failure_times(data.times[:position], unit=data.unit)
            tail_steps.append(
                _predict(
                    tail_model,
                    tail_fit.status is FitStatus.OK,
                    history,
                    float(data.intervals[position]),
                    position + 1,
                )
            )
        tail_series[name] = tail_steps
    single = {
        name: compute_metrics([step.actual for step in steps], [step.point for step in steps])
        for name, steps in series.items()
    }
    return audit_series(dataset, spec, series, tail_series, single)


def improvement(metrics: MetricSet, best: MetricSet) -> float | None:
    """Relative MAE improvement over the best single model (positive is better)."""
    if metrics.mae is None or best.mae is None or best.mae <= 0:
        return None
    return (best.mae - metrics.mae) / best.mae
