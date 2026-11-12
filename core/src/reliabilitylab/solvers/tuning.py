"""Hyperparameter search for data-driven models inside the training segment (ADR-003:
search belongs to the algorithm layer and wraps ``model.fit``)."""

import itertools
import math
import warnings
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np

from reliabilitylab.data.contracts import EventData, from_intervals
from reliabilitylab.models.base import FitConfig, FitStatus, PredStatus
from reliabilitylab.models.datadriven import DataDrivenModel
from reliabilitylab.solvers.pso import ParticleSwarm

ModelFactory = Callable[..., DataDrivenModel]


def textbook_fitness(actual: np.ndarray, predicted: np.ndarray, lo: float, hi: float) -> float:
    """Mean relative error on values normalised to [0.1, 0.9] (textbook eqs. 6.54–6.55).

    ``lo``/``hi`` come from the fitting part only. Raw-zero observations and
    normalised-zero denominators are excluded with a warning; NaN if none remain.
    Their indices are reported separately, including any overlap.
    """
    values = np.asarray(actual, dtype=float)
    zeros = np.flatnonzero(0.8 * (values - lo) / (hi - lo) + 0.1 == 0)
    raw_zeros = np.flatnonzero(values == 0)
    if len(zeros) or len(raw_zeros):
        warnings.warn(
            f"excluded normalized-zero indices {zeros.tolist()}; "
            f"raw-zero indices {raw_zeros.tolist()}",
            RuntimeWarning,
            stacklevel=2,
        )
    return _textbook_fitness(actual, predicted, lo, hi)


def _textbook_fitness(actual: np.ndarray, predicted: np.ndarray, lo: float, hi: float) -> float:
    """Compute textbook error on points excluding both categories of zero."""
    values = np.asarray(actual, float)
    a = 0.8 * (values - lo) / (hi - lo) + 0.1
    p = 0.8 * (np.asarray(predicted, float) - lo) / (hi - lo) + 0.1
    keep = (a != 0) & (values != 0)
    if not np.any(keep):
        return math.nan
    return float(np.mean(np.abs((p[keep] - a[keep]) / a[keep])))


@dataclass(frozen=True)
class Trial:
    """One evaluated hyperparameter combination."""

    params: dict[str, Any]
    fitness: float
    status: str


@dataclass(frozen=True)
class TuningResult:
    """Best combination, its fitness and every trial, in evaluation order."""

    best: dict[str, Any]
    fitness: float
    trials: tuple[Trial, ...]
    n_fit: int
    n_validation: int
    history: tuple[float, ...] = ()
    """Best fitness per PSO iteration (empty for grid search)."""
    n_zero_normalized: int = 0
    zero_normalized_indices: tuple[int, ...] = ()
    n_zero_raw: int = 0
    zero_raw_indices: tuple[int, ...] = ()


class TimeSeriesTuner:
    """Score candidates on a chronological validation tail of the *training* intervals.

    The last ``validation_fraction`` of the training intervals is held back; each candidate
    is fitted on the part before it and predicts the tail one step at a time with frozen
    parameters (history grows with the observed tail, as in a conditional holdout).
    """

    def __init__(self, validation_fraction: float = 0.2, min_validation: int = 3) -> None:
        if not 0 < validation_fraction < 1 or min_validation < 1:
            raise ValueError("invalid validation split")
        self.validation_fraction = validation_fraction
        self.min_validation = min_validation

    def split(self, n: int) -> tuple[int, int]:
        """Return (n_fit, n_validation) for a training series of length n."""
        m = max(self.min_validation, round(self.validation_fraction * n))
        if n - m < 2:
            raise ValueError("training series too short to hold out a validation tail")
        return n - m, m

    def score(
        self,
        model: DataDrivenModel,
        series: np.ndarray,
        config: FitConfig,
        *,
        warn_exclusions: bool = True,
    ) -> float:
        """Validation fitness; direct callers are warned when denominators are excluded."""
        n_fit, m = self.split(len(series))
        fit_part = series[:n_fit]
        result = model.fit(from_intervals(fit_part, unit="validation"), config)
        if result.status is not FitStatus.OK:
            return math.inf
        preds = []
        for j in range(m):
            f = model.predict_next(from_intervals(series[: n_fit + j], unit="validation"))
            if f.status is not PredStatus.OK or f.point is None:
                return math.inf
            preds.append(f.point)
        lo, hi = float(fit_part.min()), float(fit_part.max())
        if hi == lo:
            return math.inf
        metric = textbook_fitness if warn_exclusions else _textbook_fitness
        value = metric(series[n_fit:], np.array(preds), lo, hi)
        return value if math.isfinite(value) else math.inf

    def grid(
        self,
        factory: ModelFactory,
        grid: Mapping[str, Iterable[Any]],
        train: EventData,
        config: FitConfig,
    ) -> TuningResult:
        """Exhaustive search; ties keep the first combination in grid order."""
        series = np.asarray(train.intervals, dtype=float)
        names = list(grid)
        trials = []
        for values in itertools.product(*(list(grid[k]) for k in names)):
            params = dict(zip(names, values, strict=True))
            fitness = self.score(factory(**params), series, config, warn_exclusions=False)
            trials.append(Trial(params, fitness, "ok" if math.isfinite(fitness) else "failed"))
        return self._result(trials, series)

    def swarm(
        self,
        factory: ModelFactory,
        space: Mapping[str, tuple[float, float]],
        train: EventData,
        config: FitConfig,
        swarm: ParticleSwarm | None = None,
        fixed: Mapping[str, Any] | None = None,
    ) -> TuningResult:
        """PSO over ``space``, searched in log scale (textbook fig. 6.12)."""
        swarm = swarm or ParticleSwarm(seed=config.seed)
        series = np.asarray(train.intervals, dtype=float)
        names = list(space)
        bounds = [(math.log(space[k][0]), math.log(space[k][1])) for k in names]
        trials: list[Trial] = []

        def to_params(z: np.ndarray) -> dict[str, Any]:
            found = {k: float(math.exp(v)) for k, v in zip(names, z, strict=True)}
            return {**(fixed or {}), **found}

        def objective(z: np.ndarray) -> float:
            params = to_params(z)
            fitness = self.score(factory(**params), series, config, warn_exclusions=False)
            trials.append(Trial(params, fitness, "ok" if math.isfinite(fitness) else "failed"))
            return fitness

        result = swarm.minimize(objective, bounds)
        n_fit, m = self.split(len(series))
        if not math.isfinite(result.fun):
            normalized, raw = self._zero_indices(series, n_fit)
            raise ValueError(
                f"no particle produced a finite validation fitness; "
                f"normalized-zero indices={normalized}, raw-zero indices={raw}"
            )
        normalized, raw = self._zero_indices(series, n_fit)
        return TuningResult(
            to_params(result.x),
            result.fun,
            tuple(trials),
            n_fit,
            m,
            result.history,
            len(normalized),
            normalized,
            len(raw),
            raw,
        )

    @staticmethod
    def _zero_indices(series: np.ndarray, n_fit: int) -> tuple[tuple[int, ...], tuple[int, ...]]:
        """One-based indices in the original training sequence for each zero category."""
        lo, hi = float(series[:n_fit].min()), float(series[:n_fit].max())
        values = series[n_fit:]
        raw = tuple(int(i + n_fit + 1) for i in np.flatnonzero(values == 0))
        normalized = (
            tuple(
                int(i + n_fit + 1)
                for i in np.flatnonzero(0.8 * (values - lo) / (hi - lo) + 0.1 == 0)
            )
            if hi != lo
            else ()
        )
        return normalized, raw

    def _result(self, trials: list[Trial], series: np.ndarray) -> TuningResult:
        finite = [t for t in trials if math.isfinite(t.fitness)]
        n_fit, m = self.split(len(series))
        if not finite:
            normalized, raw = self._zero_indices(series, n_fit)
            raise ValueError(
                f"no candidate produced a finite validation fitness; "
                f"normalized-zero indices={normalized}, raw-zero indices={raw}"
            )
        best = min(finite, key=lambda t: t.fitness)
        normalized, raw = self._zero_indices(series, n_fit)
        return TuningResult(
            dict(best.params),
            best.fitness,
            tuple(trials),
            n_fit,
            m,
            n_zero_normalized=len(normalized),
            zero_normalized_indices=normalized,
            n_zero_raw=len(raw),
            zero_raw_indices=raw,
        )


BP_GRID = {"d": (3, 4, 5, 6, 8), "hidden": (5, 10, 20)}
"""Grid for BP from the W3 task card: window width d and hidden units k."""

SVR_SPACE = {"C": (0.1, 1000.0), "sigma": (0.01, 10.0)}
"""PSO search box for SVR (log scale); epsilon stays at 0.01."""

SVR_GRID = {"C": (0.1, 1.0, 10.0, 100.0, 1000.0), "sigma": (0.01, 0.1, 1.0, 10.0)}
"""Grid baseline for comparison with PSO."""
