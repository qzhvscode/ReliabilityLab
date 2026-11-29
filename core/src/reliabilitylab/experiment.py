"""Experiment orchestration: one auditable result for CLI, persistence and API."""

import hashlib
import math
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Literal

import numpy as np

from reliabilitylab.data.contracts import EventData, GroupedData, from_failure_times, from_grouped
from reliabilitylab.data.registry import dataset_sha256, load_dataset
from reliabilitylab.ensemble.audit import (
    AuditReport,
    AuditSpec,
    Step,
    audit_series,
    predict_step,
    ready_for_prediction,
)
from reliabilitylab.models.base import FitResult, FitStatus, IntervalForecast, PredStatus
from reliabilitylab.models.formula import formula_model
from reliabilitylab.models.nhpp import NHPP
from reliabilitylab.models.registry import builtin_registry, model_registry
from reliabilitylab.solvers import default_fit_config
from reliabilitylab.solvers.tuning import BP_GRID, SVR_SPACE, TimeSeriesTuner
from reliabilitylab.validation.holdout import HoldoutPoint, HoldoutResult, HoldoutSpec, run_holdout
from reliabilitylab.validation.metrics import compute_metrics
from reliabilitylab.validation.rolling import (
    CommonBoard,
    RollingPoint,
    RollingResult,
    RollingSpec,
    RunCancelled,
    compare_rolling,
    run_rolling,
)


@dataclass(frozen=True)
class ExperimentSpec:
    """Dataset, ordered model names, evaluation protocol and reproducibility seed."""

    dataset: str
    models: tuple[str, ...]
    mode: Literal["holdout", "rolling"]
    n_train: int | None = None
    n_test: int | None = None
    rolling: RollingSpec | None = None
    tune: bool = False
    seed: int = 0
    holdout_mode: Literal["conditional", "multistep"] = "conditional"
    formula_snapshots: dict = field(default_factory=dict)
    selection: dict | None = None
    evaluation_target: Literal["failure_interval", "interval_failure_count"] = "failure_interval"


@dataclass(frozen=True)
class ExperimentResult:
    """Persistable experiment information, model outcomes, predictions and metrics.

    ``dataset_sha256`` is the registry checksum of the exact CSV used for this
    run, not the checksum of the database row; persistence must reject a run
    whose checksum no longer matches the imported dataset.
    """

    spec: ExperimentSpec
    dataset_sha256: str
    git_commit: str | None
    started_at: datetime
    finished_at: datetime
    results: dict[str, HoldoutResult | RollingResult]
    common: CommonBoard | None
    models: dict
    tuning: dict[str, dict]
    curves: dict[str, dict[str, list[float]] | None] = field(default_factory=dict)
    prequential_recorded: bool = False
    """Whether the rolling run recorded ``u`` / ``logpdf`` for diagnostics."""


@dataclass(frozen=True)
class Progress:
    """Forecast steps completed so far; a count of steps, not an estimate of time."""

    model: str
    model_index: int
    n_models: int
    step: int
    n_steps: int

    @property
    def done(self) -> int:
        return self.model_index * self.n_steps + self.step

    @property
    def total(self) -> int:
        return self.n_models * self.n_steps


def _commit() -> str | None:
    root = Path(__file__).resolve().parents[3]
    if not (root / ".git").exists():
        return None
    try:
        return (
            subprocess.run(
                ["git", "rev-parse", "HEAD"],
                capture_output=True,
                text=True,
                check=True,
                timeout=5,
                cwd=root,
            ).stdout.strip()
            or None
        )
    except (OSError, subprocess.SubprocessError):
        return None


def _failed(name, data, start, end, mode, reason):
    fit = FitResult(name, {}, None, math.nan, math.nan, start, FitStatus.FAILED, (reason,), "", 0.0)
    forecasts = [
        IntervalForecast(i + 1, None, None, PredStatus.FAILED, reason=reason)
        for i in range(start, end)
    ]
    if mode == "rolling":
        points = tuple(
            RollingPoint(i, float(data.intervals[i]), f, False, FitStatus.FAILED, fit)
            for i, f in zip(range(start, end), forecasts, strict=True)
        )
    else:
        points = tuple(
            HoldoutPoint(i + 1, float(data.intervals[i]), f, None)
            for i, f in zip(range(start, end), forecasts, strict=True)
        )
    metric = compute_metrics(
        [float(data.intervals[i]) for i in range(start, end)], [None] * (end - start)
    )
    return (
        RollingResult(points, metric, fit, {})
        if mode == "rolling"
        else HoldoutResult(fit, points, metric, "conditional")
    )


def mean_curve(
    model: object,
    data: EventData | GroupedData,
    fit: FitResult | None,
    *,
    points: int = 200,
    horizon: float = 1.2,
) -> dict[str, list[float]] | None:
    """Sample the fitted mean function, but only for a fit that succeeded.

    A curve is a *result*, so it is withheld when the fit is missing, when its status
    is anything other than ``OK`` (``AT_BOUNDARY`` and ``NOT_IDENTIFIABLE`` included),
    when the model has no closed form, or when a sampled value is not finite. The
    caller must then explain why in ``curve_note`` instead of drawing a curve from
    parameters that did not converge.
    """
    mean = getattr(model, "mean_value", None)
    if not callable(mean) or fit is None or fit.status is not FitStatus.OK:
        return None
    end = float(data.end_time if isinstance(data, EventData) else data.edges[-1]) * horizon
    grid = np.linspace(0.0, end, points)
    try:
        values = [float(mean(float(t))) for t in grid]
    except Exception:  # EXHAUSTED or an unavailable parameter set
        return None
    if not all(math.isfinite(value) for value in values):
        return None
    return {"t": [float(t) for t in grid], "m": values}


def _snapshot_registry(spec: ExperimentSpec) -> dict:
    registry = model_registry()
    for key, snapshot in spec.formula_snapshots.items():
        if key not in spec.models or key in builtin_registry():
            raise ValueError("公式快照的键必须属于实验中的自定义模型")
        expression = snapshot["expression"]
        digest = hashlib.sha256(expression.encode("utf-8")).hexdigest()
        if digest != snapshot["sha256"]:
            raise ValueError("公式快照 SHA-256 不一致")
        registry[key] = formula_model(key, expression)
    return registry


def _grouped_result(spec, data, registry, names, started, checksum, on_progress):
    if spec.mode == "holdout" and spec.n_train is not None and spec.n_test is not None:
        start, end, refit = spec.n_train, spec.n_train + spec.n_test, None
    elif spec.mode == "rolling" and spec.rolling and spec.rolling.start is not None:
        start = spec.rolling.start
        end = spec.rolling.end if spec.rolling.end is not None else len(data.counts)
        refit = spec.rolling.refit_every
    else:
        raise ValueError("分组实验必须指定训练和预测区间")
    if not 1 <= start < end <= len(data.counts) or (refit is not None and refit < 1):
        raise ValueError("无效的分组实验窗口")
    config = default_fit_config(seed=spec.seed)
    results, curves = {}, {}
    for index, key in enumerate(names):
        model = registry[key]()
        if not isinstance(model, NHPP):
            raise ValueError(f"{key} 无法预测分组失效数")
        points, all_forecasts = [], []
        fit = None
        for i in range(start, end):
            if on_progress is not None:
                on_progress(Progress(model.name, index, len(names), i - start, end - start))
            refitted = fit is None or (refit is not None and (i - start) % refit == 0)
            if refitted:
                fit = model.fit(
                    from_grouped(data.edges[: i + 1], data.counts[:i], unit=data.unit), config
                )
            value = None
            failure = "；".join(fit.warnings)
            if model._prediction_ready():
                try:
                    value = model.mean_value(float(data.edges[i + 1])) - model.mean_value(
                        float(data.edges[i])
                    )
                except (ValueError, ArithmeticError) as exc:
                    failure = str(exc)
                if value is None or not math.isfinite(value) or value < 0:
                    value = None
                    failure = failure or "模型未给出有效的期望区间失效数"
            status = PredStatus.OK if value is not None else PredStatus.NOT_FITTED
            forecast = IntervalForecast(
                i + 1, None, value, status, reason=failure, basis="expected_path", point=value
            )
            actual = float(data.counts[i])
            if spec.mode == "rolling":
                points.append(RollingPoint(i, actual, forecast, refitted, fit.status, fit))
            else:
                points.append(HoldoutPoint(i + 1, actual, forecast, value))
            all_forecasts.append(value)
        metrics = compute_metrics(data.counts[start:end].tolist(), all_forecasts)
        name = model.name
        curves[name] = mean_curve(model, data, fit)
        if spec.mode == "rolling":
            results[name] = RollingResult(tuple(points), metrics, fit, {})
        else:
            results[name] = HoldoutResult(fit, tuple(points), metrics, spec.holdout_mode)
        if on_progress is not None:
            on_progress(Progress(model.name, index, len(names), end - start, end - start))
    common = compare_rolling(results) if spec.mode == "rolling" else None
    return ExperimentResult(
        spec,
        checksum,
        _commit(),
        started,
        datetime.now(UTC),
        results,
        common,
        {},
        {},
        curves,
    )


def run_experiment(
    spec: ExperimentSpec,
    *,
    record_logpdf: bool = False,
    record_prequential: bool = False,
    data: EventData | GroupedData | None = None,
    sha256: str | None = None,
    on_progress: Callable[[Progress], None] | None = None,
) -> ExperimentResult:
    """Run each model independently; tune/order strictly within initial history.

    ``on_progress`` may raise :class:`RunCancelled` to abandon the whole run.

    ``record_logpdf`` records per-step predictive densities for ensemble PLR weights.
    ``data`` lets the API run uploaded datasets that are not in the registry; the
    caller must then pass the checksum stored with the database row.
    """
    started = datetime.now(UTC)
    if data is None:
        data = load_dataset(spec.dataset)
        checksum = sha256 or dataset_sha256(spec.dataset)
    else:
        if not sha256:
            raise ValueError("sha256 is required when data is injected")
        checksum = sha256
    registry = _snapshot_registry(spec)
    names = [name.lower() for name in spec.models]
    if not names or len(names) != len(set(names)) or any(n not in registry for n in names):
        raise ValueError("unknown, duplicate or empty models")
    if isinstance(data, GroupedData):
        if spec.evaluation_target != "interval_failure_count":
            raise ValueError("分组实验必须明确使用区间失效数")
        return _grouped_result(spec, data, registry, names, started, checksum, on_progress)
    if spec.evaluation_target != "failure_interval":
        raise ValueError("事件实验必须使用失效间隔")
    if spec.mode == "holdout":
        if spec.n_train is None or spec.n_test is None:
            raise ValueError("holdout requires n_train and n_test")
        start, end = spec.n_train, spec.n_train + spec.n_test
    elif spec.mode == "rolling":
        rolling = spec.rolling or RollingSpec()
        start = rolling.start if rolling.start is not None else max(math.ceil(data.n / 2), 20)
        end = rolling.end if rolling.end is not None else data.n
        if rolling.refit_every < 1:
            raise ValueError("refit_every must be positive")
    else:
        raise ValueError("unknown experiment mode")
    if not 1 <= start < end <= data.n:
        raise ValueError("invalid experiment window")
    initial = from_failure_times(data.times[:start], unit=data.unit)
    config = default_fit_config(seed=spec.seed)
    results, models, tuning = {}, {}, {}

    def report(index: int, step: int) -> None:
        if on_progress is not None:
            on_progress(Progress(names[index].upper(), index, len(names), step, end - start))

    for index, key in enumerate(names):
        name = key.upper()
        report(index, 0)
        try:
            factory = registry[key]
            record = {"start_index": 1, "end_index": start, "kind": "initial_history"}
            if spec.tune and key in ("bp", "svr"):
                tuner = TimeSeriesTuner()
                found = (
                    tuner.grid(factory, BP_GRID, initial, config)
                    if key == "bp"
                    else tuner.swarm(factory, SVR_SPACE, initial, config)
                )
                factory = partial(factory, **found.best)
                record.update(
                    kind="hyperparameter_search",
                    best=found.best,
                    fitness=found.fitness,
                    n_fit=found.n_fit,
                    n_validation=found.n_validation,
                    n_zero_normalised=found.n_zero_normalized,
                    zero_normalised_indices=list(found.zero_normalized_indices),
                    n_zero_raw=found.n_zero_raw,
                    zero_raw_indices=list(found.zero_raw_indices),
                )
            if spec.mode == "rolling" and key == "arima":
                selection = factory()
                selected = selection.fit(initial, config)
                if selected.status is not FitStatus.OK:
                    raise RuntimeError(
                        f"initial ARIMA order selection failed: {selected.status}: "
                        f"{selected.warnings}"
                    )
                order = tuple(int(selected.params[x]) for x in ("p", "d", "q"))
                factory = partial(factory, order=order)
                record.update(kind="order_selection", order=order)
            if spec.mode == "rolling":
                result = run_rolling(
                    factory,
                    data,
                    rolling,
                    config,
                    record_logpdf=record_logpdf,
                    record_prequential=record_prequential,
                    on_step=lambda done, _total, index=index: report(index, done),
                )
                result = replace(result, tuning=record)
            else:
                model = factory()
                models[name] = model
                result = run_holdout(
                    model, data, HoldoutSpec(start, end - start, spec.holdout_mode), config
                )
            results[name] = result
            tuning[name] = record
        except RunCancelled:
            raise
        except Exception as exc:
            results[name] = _failed(
                name, data, start, end, spec.mode, f"{type(exc).__name__}: {exc}"
            )
            tuning[name] = {
                "start_index": 1,
                "end_index": start,
                "error": f"{type(exc).__name__}: {exc}",
            }
        report(index, end - start)
    curves: dict[str, dict[str, list[float]] | None] = {}
    for name, result in results.items():
        fitted = models.get(name)
        if fitted is None:
            fitted = getattr(result, "final_model", None)
        curves[name] = mean_curve(fitted, data, result.fit) if fitted is not None else None
    common = compare_rolling(results) if spec.mode == "rolling" else None
    return ExperimentResult(
        spec=spec,
        dataset_sha256=checksum,
        git_commit=_commit(),
        started_at=started,
        finished_at=datetime.now(UTC),
        results=results,
        common=common,
        models=models,
        tuning=tuning,
        curves=curves,
        prequential_recorded=bool(record_prequential),
    )


def run_audit(
    dataset: str,
    spec: AuditSpec,
    names: list[str] | tuple[str, ...] | None = None,
    *,
    data: EventData | None = None,
) -> AuditReport:
    """Fit once on the training segment and run the H5 weight audit.

    Lives here rather than in :mod:`reliabilitylab.ensemble.audit` because model
    fitting and the registry sit above the ensemble layer.
    """
    if data is None:
        data = load_dataset(dataset)
    if not isinstance(data, EventData):
        raise ValueError("leakage audit requires event data")
    if spec.n_train < 1 or spec.n_test < 1 or spec.n_train + spec.n_test > data.n:
        raise ValueError("invalid training/test window")
    tail = spec.resolved_tail()
    if tail >= spec.n_train:
        raise ValueError("validation tail must be shorter than the training segment")
    registry = model_registry()
    keys = [key.strip().lower() for key in names] if names else list(builtin_registry())
    unknown = [key for key in keys if key not in registry]
    if unknown:
        raise ValueError(f"unknown models: {', '.join(unknown)}")
    config = default_fit_config(spec.seed)
    series: dict[str, list[Step]] = {}
    tail_series: dict[str, list[Step]] = {}
    inner = spec.n_train - tail
    for key in keys:
        name = key.upper()
        model = registry[key]()
        fit = model.fit(from_failure_times(data.times[: spec.n_train], unit=data.unit), config)
        steps = []
        for offset in range(spec.n_test):
            position = spec.n_train + offset
            steps.append(
                predict_step(
                    model,
                    ready_for_prediction(model, fit),
                    from_failure_times(data.times[:position], unit=data.unit),
                    float(data.intervals[position]),
                    position + 1,
                )
            )
        series[name] = steps
        tail_model = registry[key]()
        tail_fit = tail_model.fit(from_failure_times(data.times[:inner], unit=data.unit), config)
        tail_series[name] = [
            predict_step(
                tail_model,
                ready_for_prediction(tail_model, tail_fit),
                from_failure_times(data.times[: inner + offset], unit=data.unit),
                float(data.intervals[inner + offset]),
                inner + offset + 1,
            )
            for offset in range(tail)
        ]
    single = {
        name: compute_metrics([step.actual for step in steps], [step.point for step in steps])
        for name, steps in series.items()
    }
    return audit_series(dataset, spec, series, tail_series, single)
