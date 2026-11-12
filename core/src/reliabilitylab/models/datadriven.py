"""Shared base for data-driven models that are not fitted by a likelihood (ARIMA, BP, SVR).

All such models answer the same question as the NHPP models (RFC H1): given the failure
intervals observed so far, predict the next failure interval.
"""

import math
import time
from abc import abstractmethod
from dataclasses import dataclass, field

import numpy as np
from numpy.typing import ArrayLike

from reliabilitylab.data.contracts import EventData, GroupedData
from reliabilitylab.models.base import (
    EstimationIssue,
    EstimationProblem,
    FitConfig,
    FitResult,
    FitStatus,
    IntervalForecast,
    PredStatus,
    ReliabilityModel,
)

NEGATIVE = "negative_interval"
"""Reason attached to a negative predicted interval; the value itself is never clipped."""


def make_windows(series: ArrayLike, d: int) -> tuple[np.ndarray, np.ndarray]:
    """Sliding-window samples: inputs x_{i−d}…x_{i−1}, target x_i (courseware P32, table 6.6).

    Raises:
        ValueError: if d < 1 or the series is not longer than d.
    """
    x = np.asarray(series, dtype=float)
    if d < 1:
        raise ValueError("window width must be at least 1")
    if x.ndim != 1 or len(x) <= d:
        raise ValueError("series must be longer than the window width")
    X = np.lib.stride_tricks.sliding_window_view(x, d)[:-1]
    return X.copy(), x[d:].copy()


@dataclass
class TrainOutcome:
    """What a data-driven model reports after training."""

    params: dict[str, float]
    status: FitStatus = FitStatus.OK
    warnings: list[str] = field(default_factory=list)
    log_lik: float = math.nan
    aic: float = math.nan


class InsufficientHistory(ValueError):
    """Raised when a prediction needs more past intervals than are available."""


class DataDrivenModel(ReliabilityModel):
    """Models trained on the interval series; parameters are frozen after ``fit``."""

    family = "ai"
    _train_series: np.ndarray | None = None

    def estimation_problem(self, data: EventData | GroupedData) -> EstimationProblem:
        """Data-driven models have no likelihood problem for the MLE solver."""
        raise TypeError("data-driven model has no likelihood")

    @abstractmethod
    def _train(self, series: np.ndarray, config: FitConfig) -> TrainOutcome:
        """Train on the training intervals only; never sees later observations."""

    @abstractmethod
    def _one_step(self, series: np.ndarray) -> float:
        """Predict the interval following ``series`` with frozen parameters."""

    def fit(self, data: EventData | GroupedData, config: FitConfig) -> FitResult:
        """Train on ``data.intervals``; exceptions become FAILED, never propagate."""
        start = time.perf_counter()
        self._metrics_backend = config.metrics_backend
        n_obs = data.n if isinstance(data, EventData) else int(data.counts.sum())
        try:
            if not isinstance(data, EventData):
                raise ValueError(f"{self.name} requires event (interval) data")
            series = np.asarray(data.intervals, dtype=float)
            outcome = self._train(series, config)
            self._train_series = series
            result = FitResult(
                self.name,
                outcome.params,
                None,
                outcome.log_lik,
                outcome.aic,
                n_obs,
                outcome.status,
                tuple(outcome.warnings),
                type(self).__name__,
                time.perf_counter() - start,
            )
        except EstimationIssue as exc:
            result = self._failed(n_obs, exc.status, exc.reason, start)
        except Exception as exc:
            result = self._failed(n_obs, FitStatus.FAILED, f"{type(exc).__name__}: {exc}", start)
        self.fit_result = result
        return result

    def _failed(self, n_obs: int, status: FitStatus, reason: str, start: float) -> FitResult:
        self._train_series = None
        return FitResult(
            self.name,
            {},
            None,
            math.nan,
            math.nan,
            n_obs,
            status,
            (reason,),
            type(self).__name__,
            time.perf_counter() - start,
        )

    def _ready(self) -> bool:
        r = self.fit_result
        return r is not None and r.status is FitStatus.OK and self._train_series is not None

    def _forecast(self, index: int, value: float, basis: str) -> IntervalForecast:
        if not math.isfinite(value):
            return IntervalForecast(
                index, None, None, PredStatus.FAILED, basis, "non-finite prediction"
            )
        reason = NEGATIVE if value < 0 else ""
        return IntervalForecast(index, None, None, PredStatus.OK, basis, reason, float(value))

    def predict_next(self, history: EventData) -> IntervalForecast:
        """One step ahead from the history's intervals, parameters frozen."""
        index = history.n + 1
        if not self._ready():
            return IntervalForecast(index, None, None, PredStatus.NOT_FITTED, "regression_point")
        try:
            with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
                value = self._one_step(np.asarray(history.intervals, dtype=float))
        except Exception as exc:
            return IntervalForecast(
                index,
                None,
                None,
                PredStatus.FAILED,
                "regression_point",
                f"{type(exc).__name__}: {exc}",
            )
        return self._forecast(index, value, "regression_point")

    def predict(self, steps: int) -> list[IntervalForecast]:
        """Recursive multi-step forecast: each prediction is fed back as the next input."""
        if steps < 0:
            raise ValueError("steps must be nonnegative")
        if not self._ready():
            n = 0 if self._train_series is None else len(self._train_series)
            return [
                IntervalForecast(n + k, None, None, PredStatus.NOT_FITTED, "recursive_point")
                for k in range(1, steps + 1)
            ]
        series = list(self._train_series)
        out = []
        for k in range(1, steps + 1):
            index = len(self._train_series) + k
            try:
                with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
                    value = self._one_step(np.asarray(series))
                forecast = self._forecast(index, value, "recursive_point")
            except Exception as exc:
                forecast = IntervalForecast(
                    index,
                    None,
                    None,
                    PredStatus.FAILED,
                    "recursive_point",
                    f"{type(exc).__name__}: {exc}",
                )
            out.append(forecast)
            if forecast.status is not PredStatus.OK:
                out.extend(
                    IntervalForecast(
                        index + offset,
                        None,
                        None,
                        PredStatus.FAILED,
                        "recursive_point",
                        "previous recursive prediction failed",
                    )
                    for offset in range(1, steps - k + 1)
                )
                break
            series.append(value)
        return out
